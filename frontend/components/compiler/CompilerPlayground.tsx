'use client';
import { setCopilotScreenContext, clearCopilotScreenContext } from '@/lib/copilot-context';

/**
 * Student Compiler Playground — modern 3-column SaaS IDE.
 * Connected to live Docker sandbox execution, multi-file cloud sessions,
 * step-through code visualization, and interactive AI coding assistant.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import {
  Play, Loader2, Copy, Check, Download, RotateCcw, Terminal, Sparkles,
  Lightbulb, Bug, ClipboardCheck, AlertTriangle, CheckCircle2, Clock,
  Cpu, Send, Info, Eraser, ChevronDown, Globe, Eye,
  FolderOpen, Save, FileCode2, Home, ChevronRight, Code2, Plus, Search,
  MoreHorizontal, Maximize2, Minimize2, Trash2, BarChart3,
  Bot, X, ArrowRight, Layers, HelpCircle, Activity, Square, Gauge, ChevronLeft,
  Zap, Keyboard, Container, RefreshCw,
} from 'lucide-react';
import StudentShell from '@/components/layout/StudentShell';
import CodeEditor from '@/components/editor/code-editor';
import CodeVisualizer from '@/components/student/CodeVisualizer';
import { executionService, type CompilerLanguage, type PlaygroundResult } from '@/services/execution.service';
import { practiceExtraService, type PlaygroundSessionRow } from '@/services/practice-extra.service';
import { aiService, type CodeAssistMode, type CodeAssistResponse } from '@/services/ai.service';
import styles from './CompilerPlayground.module.css';

const LANG_KEY = 'nexlab.compiler.lang';
const draftKey = (id: string) => `nexlab.compiler.draft.${id}`;
const stdinKey = (id: string) => `nexlab.compiler.stdin.${id}`;

function errMsg(e: unknown, fallback: string): string {
  if (axios.isAxiosError(e)) {
    const detail = (e.response?.data as { error?: string } | undefined)?.error;
    if (detail) return detail;
    if (e.code === 'ECONNABORTED') return 'Timed out waiting for the runner. Try again.';
    if (!e.response) return 'Cannot reach the server. Is the backend running?';
  }
  return e instanceof Error && e.message ? e.message : fallback;
}

function readLocal(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeLocal(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* private mode */
  }
}

function safeFileName(title: string, ext: string): string {
  const base = title.replace(/[\\/:*?"<>|]/g, '-').replace(/\s+/g, ' ').trim().slice(0, 80) || 'program';
  return base.toLowerCase().endsWith(ext.toLowerCase()) ? base : `${base}${ext}`;
}

function extOf(filename?: string): string {
  const m = /\.[A-Za-z0-9]+$/.exec(filename || '');
  return m ? m[0] : '';
}

function getLangMonogram(langId: string): string {
  const monograms: Record<string, string> = {
    python: 'PY',
    javascript: 'JS',
    typescript: 'TS',
    cpp: 'C++',
    c: 'C',
    java: 'JV',
    kotlin: 'KT',
    csharp: 'C#',
    go: 'GO',
    r: 'R',
    bash: 'SH',
    sql: 'SQL',
    html: 'HTM',
    css: 'CSS',
  };
  return monograms[langId] || langId.slice(0, 3).toUpperCase() || 'TXT';
}

function getLangBadgeColor(langId: string): { bg: string; color: string } {
  const colors: Record<string, { bg: string; color: string }> = {
    python: { bg: '#eff6ff', color: '#2563eb' },
    javascript: { bg: '#fefce8', color: '#a16207' },
    typescript: { bg: '#eff6ff', color: '#1d4ed8' },
    cpp: { bg: '#f1f5f9', color: '#334155' },
    c: { bg: '#f1f5f9', color: '#475569' },
    java: { bg: '#fff7ed', color: '#c2410c' },
    kotlin: { bg: '#faf5ff', color: '#7c3aed' },
    csharp: { bg: '#f0fdf4', color: '#15803d' },
    go: { bg: '#ecfeff', color: '#0e7490' },
    r: { bg: '#eef2ff', color: '#4338ca' },
    bash: { bg: '#f4f4f5', color: '#27272a' },
    sql: { bg: '#fdf4ff', color: '#86198f' },
    html: { bg: '#fef2f2', color: '#b91c1c' },
    css: { bg: '#eff6ff', color: '#1d4ed8' },
  };
  return colors[langId] ?? { bg: '#f5f3ff', color: '#7c3aed' };
}

interface CompilerPlaygroundProps {
  Shell?: React.ComponentType<{ activePage: string; children: React.ReactNode; noScroll?: boolean }>;
}

function getLineAndCol(text: string) {
  if (!text) return { line: 1, col: 1 };
  let line = 1;
  let lastNewline = -1;
  for (let i = 0; i < text.length; i++) {
    if (text.charCodeAt(i) === 10) {
      line++;
      lastNewline = i;
    }
  }
  return { line, col: text.length - lastNewline };
}

export default function CompilerPlayground({ Shell = StudentShell }: CompilerPlaygroundProps) {
  // ── Languages & Catalog ────────────────────────────────────────────────
  const [languages, setLanguages] = useState<CompilerLanguage[]>([]);
  const [groups, setGroups] = useState<string[]>([]);
  const [langId, setLangId] = useState('');
  const [catalogError, setCatalogError] = useState('');
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [dockerRunnerEnabled, setDockerRunnerEnabled] = useState<boolean | null>(null);

  // ── Buffer & Stdin ─────────────────────────────────────────────────────
  const [code, setCode] = useState('');
  const [debouncedCode, setDebouncedCode] = useState('');
  const [stdin, setStdin] = useState('');

  const { line: cursorLine, col: cursorCol } = useMemo(() => getLineAndCol(code), [code]);

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedCode(code), 600);
    return () => window.clearTimeout(t);
  }, [code]);

  // ── Execution Result ───────────────────────────────────────────────────
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<PlaygroundResult | null>(null);
  const [runError, setRunError] = useState('');
  const [typedLines, setTypedLines] = useState<string[]>([]);
  const [typingDone, setTypingDone] = useState(false);
  const [phase, setPhase] = useState<'idle' | 'compiling' | 'running' | 'done' | 'failed'>('idle');
  const typeTimerRef = useRef<number | null>(null);
  const termBodyRef = useRef<HTMLDivElement | null>(null);
  const runSeqRef = useRef<number>(0);

  // ── Live Browser Preview (HTML/CSS) ────────────────────────────────────
  const [previewSrc, setPreviewSrc] = useState<string | null>(null);
  const previewTimerRef = useRef<number | null>(null);

  // ── My Files (Cloud Persistence) ───────────────────────────────────────
  const [files, setFiles] = useState<PlaygroundSessionRow[]>([]);
  const [filesSearch, setFilesSearch] = useState('');
  const [currentFileId, setCurrentFileId] = useState<string | null>(null);
  const [fileTitle, setFileTitle] = useState<string | null>('main.py');
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const [newFilePrompt, setNewFilePrompt] = useState(false);
  const [newFileName, setNewFileName] = useState('');
  const [fileMenuOpenId, setFileMenuOpenId] = useState<string | null>(null);

  // ── Left Files Panel: Resizing & Collapse ──────────────────────────────
  const [filesWidth, setFilesWidth] = useState<number>(220);
  const [filesCollapsed, setFilesCollapsed] = useState<boolean>(false);
  const [isDraggingFilesResizer, setIsDraggingFilesResizer] = useState<boolean>(false);
  const [mobilePane, setMobilePane] = useState<'files' | 'editor' | 'inspector'>('editor');
  const startFilesDragX = useRef<number>(0);
  const startFilesWidth = useRef<number>(220);

  const handleMouseDownFilesResizer = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    setIsDraggingFilesResizer(true);
    startFilesDragX.current = e.clientX;
    startFilesWidth.current = filesWidth;
  }, [filesWidth]);

  useEffect(() => {
    if (!isDraggingFilesResizer) return;
    const onMouseMove = (e: MouseEvent) => {
      const delta = e.clientX - startFilesDragX.current;
      const nextWidth = Math.max(180, Math.min(480, startFilesWidth.current + delta));
      setFilesWidth(nextWidth);
    };
    const onMouseUp = () => {
      setIsDraggingFilesResizer(false);
    };
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    return () => {
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };
  }, [isDraggingFilesResizer]);

  // ── Right Inspector Panel: Tabs & Features ─────────────────────────────
  const [activeRightTab, setActiveRightTab] = useState<'visualization' | 'input' | 'performance'>('visualization');
  const [vizOpen, setVizOpen] = useState(false);
  const [inspectorWidth, setInspectorWidth] = useState<number>(340);
  const [inspectorCollapsed, setInspectorCollapsed] = useState<boolean>(false);
  const [isDraggingResizer, setIsDraggingResizer] = useState<boolean>(false);
  const startDragX = useRef<number>(0);
  const startWidth = useRef<number>(340);
  const preCopilotPanelsRef = useRef<{ files: boolean; inspector: boolean } | null>(null);

  // Auto-collapse side panes when the VS Code-style Docked Copilot opens so the code editor never collapses
  useEffect(() => {
    if (typeof document === 'undefined') return;
    const syncPanels = () => {
      const docked = document.documentElement.getAttribute('data-copilot-docked') === 'true';
      if (docked) {
        if (!preCopilotPanelsRef.current) {
          preCopilotPanelsRef.current = { files: filesCollapsed, inspector: inspectorCollapsed };
        }
        setFilesCollapsed(true);
        setInspectorCollapsed(true);
      } else if (preCopilotPanelsRef.current) {
        setFilesCollapsed(preCopilotPanelsRef.current.files);
        setInspectorCollapsed(preCopilotPanelsRef.current.inspector);
        preCopilotPanelsRef.current = null;
      }
    };
    syncPanels();
    const obs = new MutationObserver(syncPanels);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-copilot-docked'] });
    return () => obs.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Push live compiler code & language into Copilot screen context
  useEffect(() => {
    setCopilotScreenContext({
      page_title: fileTitle ? `Compiler · ${fileTitle}` : 'Compiler',
      language: langId || undefined,
      code: (debouncedCode || '').slice(0, 6000),
    });
  }, [fileTitle, langId, debouncedCode]);

  useEffect(() => {
    return () => {
      clearCopilotScreenContext();
    };
  }, []);

  const handleMouseDownResizer = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    setIsDraggingResizer(true);
    startDragX.current = e.clientX;
    startWidth.current = inspectorWidth;
  }, [inspectorWidth]);

  useEffect(() => {
    if (!isDraggingResizer) return;
    const onMouseMove = (e: MouseEvent) => {
      const delta = startDragX.current - e.clientX;
      const nextWidth = Math.max(280, Math.min(720, startWidth.current + delta));
      setInspectorWidth(nextWidth);
    };
    const onMouseUp = () => {
      setIsDraggingResizer(false);
    };
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    return () => {
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };
  }, [isDraggingResizer]);

  // ── AI Assistant (Inline & Popup Drawer) ────────────────────────────────
  const [aiPopupOpen, setAiPopupOpen] = useState(false);
  const [assist, setAssist] = useState<CodeAssistResponse | null>(null);
  const [assistBusy, setAssistBusy] = useState<CodeAssistMode | null>(null);
  const [assistError, setAssistError] = useState('');
  const [question, setQuestion] = useState('');
  const [aiMessages, setAiMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string; time: string }>>([
    {
      role: 'assistant',
      text: 'Hello! I am your NexLab coding assistant. Ask me to explain code, diagnose errors, or suggest optimizations.',
      time: 'Just now',
    },
  ]);

  // ── UI Helpers ─────────────────────────────────────────────────────────
  const [toast, setToast] = useState<{ msg: string; err?: boolean } | null>(null);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const toastTimer = useRef<number | null>(null);
  const suppressDirty = useRef(true);

  useEffect(() => {
    if (!fileMenuOpenId) return;
    const closeMenu = () => setFileMenuOpenId(null);
    window.addEventListener('click', closeMenu);
    return () => window.removeEventListener('click', closeMenu);
  }, [fileMenuOpenId]);

  useEffect(() => {
    if (!shortcutsOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShortcutsOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [shortcutsOpen]);

  const lang = useMemo(
    () => languages.find((l) => l.id === langId) ?? null,
    [languages, langId],
  );
  const isBrowserLang = lang?.engine === 'browser';

  const codeRef = useRef(code);
  codeRef.current = code;
  const stdinRef = useRef(stdin);
  stdinRef.current = stdin;

  const flash = useCallback((msg: string, err = false) => {
    setToast({ msg, err });
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), err ? 4000 : 2500);
  }, []);

  // ── Load Catalog & Initial File ────────────────────────────────────────
  useEffect(() => {
    let alive = true;
    executionService.listLanguages()
      .then(({ languages: list, groups: order, docker_runner_enabled }) => {
        if (!alive) return;
        setLanguages(list);
        setGroups(order);
        setDockerRunnerEnabled(docker_runner_enabled !== false);
        const saved = readLocal(LANG_KEY);
        const initial = list.find((l) => l.id === saved) ?? list.find((l) => l.id === 'python') ?? list[0];
        if (!initial) return;
        setLangId(initial.id);
        suppressDirty.current = true;
        setCode(readLocal(draftKey(initial.id)) ?? initial.starter);
        setStdin(readLocal(stdinKey(initial.id)) ?? '');
        setFileTitle(initial.filename);
        setDirty(false);
      })
      .catch((e) => {
        if (alive) setCatalogError(errMsg(e, 'Could not load languages.'));
      })
      .finally(() => {
        if (alive) setLoadingCatalog(false);
      });
    return () => { alive = false; };
  }, []);

  // ── Load Cloud Files ───────────────────────────────────────────────────
  const loadFiles = useCallback(async () => {
    try {
      const r = await practiceExtraService.playgroundSessions();
      setFiles(r.sessions ?? []);
    } catch {
      /* ignore file loading error on mount */
    }
  }, []);

  useEffect(() => {
    loadFiles();
  }, [loadFiles]);

  // ── Persist Draft Locally ──────────────────────────────────────────────
  useEffect(() => {
    if (!langId) return;
    const t = window.setTimeout(() => {
      writeLocal(draftKey(langId), code);
      writeLocal(stdinKey(langId), stdin);
    }, 800);
    return () => window.clearTimeout(t);
  }, [code, stdin, langId]);

  const buildPreviewDoc = useCallback((src: string, id: string) => {
    if (id === 'css') {
      return `<!DOCTYPE html><html><head><style>${src}</style></head><body><h1>NexLab Preview</h1><p>Sample styled text with dynamic CSS.</p><button>Action Button</button></body></html>`;
    }
    return src;
  }, []);

  const refreshPreviewNow = useCallback(() => {
    if (!isBrowserLang) return;
    if (previewTimerRef.current) clearTimeout(previewTimerRef.current);
    setPreviewSrc(buildPreviewDoc(codeRef.current, langId));
  }, [buildPreviewDoc, isBrowserLang, langId]);

  // ── Live Browser Preview (HTML/CSS) ────────────────────────────────────
  useEffect(() => {
    if (!isBrowserLang) { setPreviewSrc(null); return; }
    if (previewTimerRef.current) clearTimeout(previewTimerRef.current);
    previewTimerRef.current = window.setTimeout(() => {
      setPreviewSrc(buildPreviewDoc(code, langId));
    }, 300);
    return () => { if (previewTimerRef.current) clearTimeout(previewTimerRef.current); };
  }, [buildPreviewDoc, code, isBrowserLang, langId]);

  const handleCodeChange = useCallback((nextCode: string) => {
    setCode(nextCode);
    if (suppressDirty.current) {
      suppressDirty.current = false;
      return;
    }
    setDirty(true);
  }, []);

  // ── Switch Language ────────────────────────────────────────────────────
  const switchLanguage = useCallback((nextId: string) => {
    if (nextId === langId) return;
    if (langId) {
      writeLocal(draftKey(langId), codeRef.current);
      writeLocal(stdinKey(langId), stdinRef.current);
    }
    const next = languages.find((l) => l.id === nextId);
    if (!next) return;
    runSeqRef.current += 1;
    setRunning(false);
    setLangId(next.id);
    writeLocal(LANG_KEY, next.id);
    suppressDirty.current = true;
    setCode(readLocal(draftKey(next.id)) ?? next.starter);
    setStdin(readLocal(stdinKey(next.id)) ?? '');
    setCurrentFileId(null);
    setFileTitle(next.filename);
    setDirty(false);
    setLastSavedAt(null);
    setConfirmReset(false);
    setResult(null);
    setRunError('');
    setTypedLines([]);
    setTypingDone(false);
    setPhase('idle');
    setAssist(null);
    setAssistError('');
  }, [langId, languages]);

  // ── Diagnostics string for AI ──────────────────────────────────────────
  const diagnostics = useMemo(() => {
    if (!result) return '';
    return [result.compile_output, result.stderr, result.message]
      .filter((s) => s && s.trim())
      .join('\n')
      .trim();
  }, [result]);

  // ── Algorithmic Optimization & Performance Analysis ────────────────────
  const optimizationData = useMemo(() => {
    if (!code) return null;
    const lines = code.split('\n');
    let loopCount = 0;
    let nestedLoops = false;
    const indentStack: number[] = [];

    lines.forEach((line) => {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('//')) return;
      const isLoop = /^(for\b|while\b)/.test(trimmed);
      const indent = line.search(/\S/);

      if (isLoop) {
        loopCount++;
        if (indentStack.length > 0 && indent > indentStack[indentStack.length - 1]) {
          nestedLoops = true;
        }
        indentStack.push(indent);
      } else {
        while (indentStack.length > 0 && indent <= indentStack[indentStack.length - 1]) {
          indentStack.pop();
        }
      }
    });

    const hasRecursion = /def\s+(\w+)/.test(code) && Boolean(code.match(/def\s+(\w+)[\s\S]*?\b\1\s*\(/));

    let estimatedTime = 'O(1) Constant';
    if (nestedLoops) estimatedTime = 'O(n²) Quadratic';
    else if (loopCount > 0) estimatedTime = 'O(n) Linear';
    else if (hasRecursion) estimatedTime = 'O(log n) / O(2ⁿ) Recursive';

    const estimatedSpace = hasRecursion ? 'O(n) Stack Frames' : 'O(1) Auxiliary';

    const timeMs = result?.time_ms ?? null;
    const memKb = result?.memory_kb ?? null;

    let status: 'optimized' | 'moderate' | 'suboptimal' = 'optimized';
    let verdictTitle = 'Highly Optimized';
    let verdictDesc = 'No redundant overhead detected. Clean algorithmic execution with constant space overhead.';

    if (nestedLoops) {
      status = 'moderate';
      verdictTitle = 'Moderate Complexity — Nested Loop';
      verdictDesc = 'Nested loop detected. If processing larger inputs, consider hash mapping or direct indexing to achieve O(n).';
    } else if (timeMs && timeMs > 1500) {
      status = 'suboptimal';
      verdictTitle = 'High Execution Latency';
      verdictDesc = 'Execution time is near the 2.0s sandbox limit. Check loop bounds or potential redundant calculations.';
    } else if (memKb && memKb > 100 * 1024) {
      status = 'moderate';
      verdictTitle = 'Higher Memory Footprint';
      verdictDesc = 'Memory allocation is over 100 MB. Ensure unused structures are dereferenced.';
    }

    return {
      estimatedTime,
      estimatedSpace,
      hasRecursion,
      nestedLoops,
      loopCount,
      status,
      verdictTitle,
      verdictDesc,
      timeMs,
      memKb,
    };
  }, [code, result]);

  // ── Typewriter Animation on Execution Result ───────────────────────────
  useEffect(() => {
    if (!result) {
      setTypedLines([]);
      setTypingDone(false);
      setPhase('idle');
      return;
    }
    const allLines: string[] = [];
    if (result.compile_output?.trim()) {
      allLines.push(...result.compile_output.trimEnd().split('\n').map(l => `\x01${l}`));
    }
    if (result.stdout?.trim()) {
      allLines.push(...result.stdout.trimEnd().split('\n'));
    }
    if (result.stderr?.trim()) {
      allLines.push(...result.stderr.trimEnd().split('\n').map(l => `\x02${l}`));
    }
    if (result.message?.trim() && !result.stdout?.trim() && !result.stderr?.trim()) {
      allLines.push(`\x03${result.message.trim()}`);
    }
    if (allLines.length === 0) allLines.push('\x04');

    const safeLines = allLines.map(l => (typeof l === 'string' ? l.replace(/\r/g, '') : ''));
    setTypedLines([]);
    setTypingDone(false);
    setPhase(result.success ? 'done' : 'failed');

    let i = 0;
    function tick() {
      if (i >= safeLines.length) { setTypingDone(true); return; }
      setTypedLines(prev => [...prev, safeLines[i]]);
      i++;
      window.setTimeout(() => {
        if (termBodyRef.current) termBodyRef.current.scrollTop = termBodyRef.current.scrollHeight;
      }, 20);
      typeTimerRef.current = window.setTimeout(tick, i === 1 ? 50 : 20);
    }
    typeTimerRef.current = window.setTimeout(tick, 60);
    return () => { if (typeTimerRef.current) clearTimeout(typeTimerRef.current); };
  }, [result]);

  // ── Run Code ───────────────────────────────────────────────────────────
  const run = useCallback(async () => {
    if (!lang || running) return;
    if (isBrowserLang) {
      refreshPreviewNow();
      return;
    }
    if (dockerRunnerEnabled === false) {
      setRunError('The server-side code runner is currently disabled. HTML/CSS browser preview is still available.');
      setResult(null);
      return;
    }
    if (!code.trim()) {
      setRunError('Write some code before running.');
      setResult(null);
      return;
    }
    const seq = ++runSeqRef.current;
    setRunning(true);
    setRunError('');
    setPhase('running');
    try {
      const res = await executionService.runPlayground({
        code, language: lang.id, stdin: stdin || undefined,
      });
      if (runSeqRef.current !== seq) return;
      setResult(res);
    } catch (e) {
      if (runSeqRef.current !== seq) return;
      setResult(null);
      setRunError(errMsg(e, 'Execution failed.'));
      setPhase('failed');
    } finally {
      if (runSeqRef.current === seq) {
        setRunning(false);
      }
    }
  }, [code, dockerRunnerEnabled, isBrowserLang, lang, refreshPreviewNow, running, stdin]);

  const stopRun = useCallback(() => {
    runSeqRef.current += 1;
    setRunning(false);
    setPhase('idle');
    setResult(null);
    setTypedLines([]);
    setTypingDone(false);
    setRunError('Execution stopped.');
  }, []);

  // ── File Management ────────────────────────────────────────────────────
  const openFile = useCallback(async (id: string) => {
    try {
      const s = await practiceExtraService.getPlaygroundSession(id);
      const target = languages.find((l) => l.id === s.language);
      if (target && target.id !== langId) {
        setLangId(target.id);
      }
      suppressDirty.current = true;
      setCode(s.code ?? '');
      setStdin(s.stdin_data ?? '');
      setCurrentFileId(s.id);
      setFileTitle(s.title || 'Untitled');
      setDirty(false);
      setLastSavedAt(null);
      setConfirmReset(false);
      setResult(null);
      setRunError('');
      setTypedLines([]);
      setTypingDone(false);
      setPhase('idle');
      setFileMenuOpenId(null);
      flash(`Opened “${s.title || 'Untitled'}”`);
    } catch (e) {
      flash(errMsg(e, 'Could not open file.'), true);
    }
  }, [flash, langId, languages]);

  const saveFile = useCallback(async (opts?: { asNew?: boolean; name?: string }) => {
    if (!lang || !code.trim()) {
      flash('Editor is empty.', true);
      return;
    }
    setSaving(true);
    try {
      const title = opts?.name || fileTitle || lang.filename;
      const s = await practiceExtraService.savePlaygroundSession({
        id: opts?.asNew ? undefined : (currentFileId ?? undefined),
        title,
        language: lang.id,
        code,
        stdin_data: stdin || undefined,
      });
      setCurrentFileId(s.id);
      setFileTitle(s.title || title);
      setDirty(false);
      setLastSavedAt(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
      setFiles((prev) => [s, ...prev.filter((f) => f.id !== s.id)]);
      flash(`Saved “${s.title || title}”`);
    } catch (e) {
      flash(errMsg(e, 'Failed to save file.'), true);
    } finally {
      setSaving(false);
    }
  }, [code, currentFileId, fileTitle, flash, lang, stdin]);

  const handleCreateNewFile = async () => {
    if (!newFileName.trim()) return;
    const title = newFileName.trim();
    setNewFilePrompt(false);
    setNewFileName('');
    await saveFile({ asNew: true, name: title });
  };

  const deleteFile = useCallback(async (id: string) => {
    try {
      await practiceExtraService.deletePlaygroundSession(id);
      setFiles((prev) => prev.filter((f) => f.id !== id));
      setFileMenuOpenId(null);
      if (id === currentFileId) {
        setCurrentFileId(null);
        setFileTitle(lang?.filename || 'main.py');
      }
      flash('File deleted');
    } catch (e) {
      flash(errMsg(e, 'Failed to delete file.'), true);
    }
  }, [currentFileId, flash, lang]);

  const downloadCode = useCallback(() => {
    if (!lang) return;
    const blob = new Blob([code], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fileTitle ? safeFileName(fileTitle, extOf(lang.filename)) : lang.filename;
    a.click();
    URL.revokeObjectURL(url);
  }, [code, fileTitle, lang]);

  const copyCode = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
      flash('Code copied to clipboard!');
    } catch {
      flash('Clipboard access was blocked.', true);
    }
  }, [code, flash]);

  // ── Keyboard Shortcuts (Ctrl+Enter, Ctrl+S) ────────────────────────────
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        run();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        void saveFile();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [run, saveFile]);

  // ── AI Coding Assistant ────────────────────────────────────────────────
  const askAssist = useCallback(async (mode: CodeAssistMode, customQuestion?: string) => {
    if (!lang || assistBusy) return;
    setAssistBusy(mode);
    setAssistError('');
    const promptText = customQuestion || question;
    if (promptText.trim()) {
      setAiMessages(prev => [
        ...prev,
        { role: 'user', text: promptText.trim(), time: 'Just now' },
      ]);
    }
    try {
      const res = await aiService.codeAssist({
        mode,
        code,
        language: lang.id,
        error: diagnostics || undefined,
        stdout: result?.stdout || undefined,
        question: promptText.trim() || undefined,
      });
      setAssist(res);
      setAiMessages(prev => [
        ...prev,
        { role: 'assistant', text: res.answer, time: 'Just now' },
      ]);
      if (mode === 'ask') setQuestion('');
    } catch (e) {
      setAssistError(errMsg(e, 'Assistant is currently unavailable.'));
    } finally {
      setAssistBusy(null);
    }
  }, [assistBusy, code, diagnostics, lang, question, result]);

  // Filtered files for search
  const filteredFiles = useMemo(() => {
    const q = filesSearch.trim().toLowerCase();
    if (!q) return files;
    return files.filter(f => (f.title || '').toLowerCase().includes(q) || (f.language || '').toLowerCase().includes(q));
  }, [files, filesSearch]);

  const totalBytes = useMemo(() => {
    return files.reduce((acc, f) => acc + (f.code?.length || 0), code.length);
  }, [code.length, files]);

  return (
    <Shell activePage="Compiler">
      {/* ═══════════════════════════════════════════════════════════════════
          1. HEADER ROW WITH BREADCRUMB & INSPIRATIONAL QUOTE
          ═══════════════════════════════════════════════════════════════════ */}
      <div className={styles.heroRow}>
        <div className={styles.heroLeft}>
          <div className={styles.breadcrumbBar}>
            <Home size={14} className={styles.breadHome} />
            <ChevronRight size={12} className={styles.breadSep} />
            <span>Compiler</span>
            <ChevronRight size={12} className={styles.breadSep} />
            <span className={styles.breadActive}>Playground</span>
          </div>
          <h1 className={styles.playgroundTitle}>Compiler Playground</h1>
          <p className={styles.playgroundSubtitle}>
            Write, run and debug your code in {languages.length ? `${languages.length} languages` : 'multiple languages'} — nothing here is graded, so experiment freely.
          </p>
        </div>

        <div className={styles.quoteCard}>
          <div className={styles.quoteContent}>
            <p className={styles.quoteText}>&ldquo;Code. Experiment. Learn.<br />No Limits.&rdquo;</p>
          </div>
          <div className={styles.quoteIconBadge}>
            <Code2 size={24} />
          </div>
        </div>
      </div>

      {catalogError && (
        <div role="alert" className={styles.catalogErrorBanner}>
          <AlertTriangle size={17} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong style={{ display: 'block', marginBottom: 2 }}>Could not load language catalog</strong>
            <span>{catalogError}</span>
          </div>
        </div>
      )}

      {dockerRunnerEnabled === false && !isBrowserLang && (
        <div role="status" style={{
          display: 'flex', alignItems: 'flex-start', gap: 11, margin: '0 0 14px',
          padding: '12px 15px', borderRadius: 12, background: '#fff7ed',
          border: '1px solid #fed7aa', color: '#7c2d12', fontSize: 13,
        }}>
          <AlertTriangle size={17} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong style={{ display: 'block', marginBottom: 3 }}>Server-side execution is unavailable</strong>
            <span>The runner is disabled on this environment. You can still edit, save, or download code; HTML and CSS have browser-based live preview.</span>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════
          2. TOP ACTION TOOLBAR
          ═══════════════════════════════════════════════════════════════════ */}
      <div className={styles.topToolbar}>
        <div className={styles.toolbarLeft}>
          {/* Language Selector */}
          <div className={styles.langSelectorWrap}>
            <div className={styles.langIconBox}>
              <span className={styles.langMonogramBadge} style={getLangBadgeColor(langId)}>
                {getLangMonogram(langId)}
              </span>
            </div>
            <select
              className={styles.langDropdown}
              aria-label="Programming language"
              value={langId}
              onChange={(e) => switchLanguage(e.target.value)}
              disabled={loadingCatalog || languages.length === 0}
            >
              {loadingCatalog && <option value="">Loading languages…</option>}
              {groups.map((g) => (
                <optgroup key={g} label={g}>
                  {languages.filter(l => l.group === g).map(l => (
                    <option key={l.id} value={l.id}>{l.label} — {l.version}</option>
                  ))}
                </optgroup>
              ))}
            </select>
            <ChevronDown size={14} className={styles.chevronIcon} />
          </div>

          {/* Primary Run Button */}
          <button
            id="runCodeBtn"
            className={styles.primaryRunBtn}
            onClick={isBrowserLang ? refreshPreviewNow : run}
            disabled={running || !lang || (!isBrowserLang && dockerRunnerEnabled === false)}
            title={dockerRunnerEnabled === false && !isBrowserLang ? 'Server-side execution is unavailable' : isBrowserLang ? 'Refresh live browser preview' : 'Run code (Ctrl+Enter)'}
          >
            {running ? (
              <Loader2 size={15} className={styles.spin} />
            ) : isBrowserLang ? (
              <Globe size={15} />
            ) : (
              <Play size={15} fill="currentColor" />
            )}
            <span>{running ? 'Running…' : isBrowserLang ? 'Refresh Preview' : 'Run'}</span>
            {!isBrowserLang && <span className={styles.ctrlKbd}>Ctrl+Enter</span>}
          </button>

          {/* Visualize Button */}
          <button
            className={`${styles.secondaryToolBtn} ${activeRightTab === 'visualization' ? styles.toolActive : ''}`}
            onClick={() => {
              setActiveRightTab('visualization');
              if (inspectorCollapsed) setInspectorCollapsed(false);
            }}
            title="Step-through execution visualizer"
          >
            <Eye size={15} />
            <span>Visualize</span>
          </button>

          {/* AI Assistant Button */}
          <button
            className={`${styles.secondaryToolBtn} ${aiPopupOpen ? styles.toolActive : ''}`}
            onClick={() => setAiPopupOpen(v => !v)}
            title="Open AI Coding Companion (Explain, Debug, Optimize)"
          >
            <Sparkles size={15} />
            <span>AI Assistant</span>
          </button>

          {/* Stop Button */}
          <button
            className={styles.stopBtn}
            onClick={stopRun}
            disabled={!running}
            title="Stop execution"
          >
            <Square size={13} fill="currentColor" />
            <span>Stop</span>
          </button>
        </div>

        {/* Right Toolbar Actions */}
        <div className={styles.toolbarRight}>
          <button
            className={styles.toolActionBtn}
            onClick={() => saveFile()}
            disabled={saving}
            title="Save to My Files (Ctrl+S)"
          >
            {saving ? <Loader2 size={14} className={styles.spin} /> : <Save size={14} />}
            <span>{saving ? 'Saving…' : 'Save'}</span>
          </button>

          <button
            className={styles.toolActionBtn}
            onClick={downloadCode}
            disabled={!lang}
            title="Download code"
          >
            <Download size={14} />
            <span>Download</span>
          </button>
        </div>
      </div>

      {lang?.hint && (
        <div className={styles.langHintBar} role="note">
          <Info size={14} style={{ flexShrink: 0 }} />
          <span>{lang.hint}</span>
        </div>
      )}

      {/* Mobile pane switcher (<= 860px) */}
      <div className={styles.mobilePaneSwitcher} role="tablist" aria-label="Workspace panes">
        <button
          type="button"
          role="tab"
          aria-selected={mobilePane === 'files'}
          className={`${styles.mobilePaneBtn} ${mobilePane === 'files' ? styles.mobilePaneBtnActive : ''}`}
          onClick={() => { setMobilePane('files'); setFilesCollapsed(false); }}
        >
          <FolderOpen size={14} />
          <span>Files</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mobilePane === 'editor'}
          className={`${styles.mobilePaneBtn} ${mobilePane === 'editor' ? styles.mobilePaneBtnActive : ''}`}
          onClick={() => setMobilePane('editor')}
        >
          <FileCode2 size={14} />
          <span>Editor</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mobilePane === 'inspector'}
          className={`${styles.mobilePaneBtn} ${mobilePane === 'inspector' ? styles.mobilePaneBtnActive : ''}`}
          onClick={() => { setMobilePane('inspector'); setInspectorCollapsed(false); }}
        >
          <Eye size={14} />
          <span>Inspector</span>
        </button>
      </div>

      {/* ═══════════════════════════════════════════════════════════════════
          3. MAIN 3-COLUMN WORKSPACE
          ═══════════════════════════════════════════════════════════════════ */}
      <div
        className={styles.workspaceLayout}
        data-mobile-pane={mobilePane}
        style={{
          ['--workspace-cols' as string]: [
            filesCollapsed ? '48px' : `${filesWidth}px`,
            !filesCollapsed ? '10px' : null,
            'minmax(0, 1fr)',
            !inspectorCollapsed ? '10px' : null,
            inspectorCollapsed ? '48px' : `${inspectorWidth}px`,
          ]
            .filter(Boolean)
            .join(' '),
          ['--files-col' as string]: `${filesWidth}px`,
          ['--inspector-col' as string]: `${inspectorWidth}px`,
        } as React.CSSProperties}
      >

        {/* ── LEFT COLUMN: COLLAPSED DOCK OR RESIZABLE MY FILES ── */}
        {filesCollapsed ? (
          <div
            className={`${styles.collapsedDock} ${styles.filesPaneWrap}`}
            onClick={() => setFilesCollapsed(false)}
            title="Click to expand My Files panel"
          >
            <button type="button" className={styles.dockExpandBtn} title="Expand My Files" aria-label="Expand My Files panel">
              <ChevronRight size={16} />
            </button>
            <div className={styles.dockLabel}>
              <span>MY FILES</span>
            </div>
            <div className={styles.dockIcons}>
              <FolderOpen size={16} />
              <FileCode2 size={16} />
            </div>
          </div>
        ) : (
          <aside className={`${styles.filesSidebar} ${styles.filesPaneWrap}`}>
            <div className={styles.filesHeader}>
              <div className={styles.filesTitleGroup}>
                <FolderOpen size={16} color="#7c3aed" />
                <span>My Files</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <button
                  className={styles.filesAddBtn}
                  onClick={() => setNewFilePrompt(true)}
                  title="Create new file"
                >
                  <Plus size={16} strokeWidth={2.5} />
                </button>
                <button
                  className={styles.collapseToggleBtn}
                  onClick={() => setFilesCollapsed(true)}
                  title="Minimize My Files panel"
                >
                  <ChevronLeft size={15} />
                </button>
              </div>
            </div>

            {/* Inline Create File Prompt */}
            {newFilePrompt && (
              <div style={{ display: 'flex', gap: 6, marginBottom: 4 }}>
                <input
                  type="text"
                  className={styles.fileSearchInput}
                  placeholder="filename.py"
                  value={newFileName}
                  onChange={e => setNewFileName(e.target.value)}
                  autoFocus
                  onKeyDown={e => {
                    if (e.key === 'Enter') handleCreateNewFile();
                    if (e.key === 'Escape') setNewFilePrompt(false);
                  }}
                />
                <button
                  onClick={handleCreateNewFile}
                  className={styles.filesAddBtn}
                  style={{ borderRadius: 8, padding: '0 8px' }}
                  title="Confirm"
                >
                  <Check size={14} />
                </button>
                <button
                  onClick={() => setNewFilePrompt(false)}
                  className={styles.filesAddBtn}
                  style={{ background: '#e2e8f0', color: '#64748b', borderRadius: 8, padding: '0 8px' }}
                  title="Cancel"
                >
                  <X size={14} />
                </button>
              </div>
            )}

            {/* Search files */}
            <div className={styles.fileSearchWrap}>
              <Search size={14} className={styles.fileSearchIcon} />
              <input
                type="text"
                className={styles.fileSearchInput}
                aria-label="Search files"
                placeholder="Search files..."
                value={filesSearch}
                onChange={e => setFilesSearch(e.target.value)}
              />
            </div>

            {/* Files List */}
            <div className={styles.filesList} tabIndex={0} role="region" aria-label="Saved files list">
              {/* Active Workspace Buffer Item if not yet saved */}
              <div
                className={`${styles.fileItemRow} ${!currentFileId ? styles.fileItemActive : ''}`}
                onClick={() => {
                  setCurrentFileId(null);
                  setFileTitle(lang?.filename || 'main.py');
                }}
              >
                <div className={styles.fileItemLeft}>
                  <span className={`${styles.langMonogramBadge} ${styles.langMonogramSm}`} style={getLangBadgeColor(langId)}>
                    {getLangMonogram(langId)}
                  </span>
                  <span className={styles.fileNameText}>{fileTitle || lang?.filename || 'main.py'}</span>
                </div>
                <span style={{ fontSize: 10, color: '#10b981', fontWeight: 700 }}>Active</span>
              </div>

              {/* Saved Files from Cloud */}
              {filteredFiles.map((file) => {
                const isActive = currentFileId === file.id;
                const badge = getLangBadgeColor(file.language || 'python');
                return (
                  <div
                    key={file.id}
                    className={`${styles.fileItemRow} ${isActive ? styles.fileItemActive : ''}`}
                    onClick={() => openFile(file.id)}
                  >
                    <div className={styles.fileItemLeft}>
                      <span className={`${styles.langMonogramBadge} ${styles.langMonogramSm}`} style={badge}>
                        {getLangMonogram(file.language || 'python')}
                      </span>
                      <span className={styles.fileNameText}>{file.title || 'Untitled'}</span>
                    </div>

                    <button
                      type="button"
                      className={styles.fileItemMenuBtn}
                      onClick={(e) => {
                        e.stopPropagation();
                        setFileMenuOpenId(fileMenuOpenId === file.id ? null : file.id);
                      }}
                      title="File actions"
                      aria-label={`Actions for ${file.title || 'file'}`}
                    >
                      <MoreHorizontal size={14} />
                    </button>

                    {fileMenuOpenId === file.id && (
                      <div
                        className={styles.fileMenuDropdown}
                        onClick={e => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          className={styles.fileMenuDeleteBtn}
                          onClick={() => deleteFile(file.id)}
                        >
                          <Trash2 size={12} />
                          <span>Delete</span>
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

          <button className={styles.newFileButtonRow} onClick={() => setNewFilePrompt(true)}>
            <Plus size={14} />
            <span>New File</span>
          </button>

          {/* Storage Quota & Status */}
          <div className={styles.storageSection}>
            <div className={styles.storageTextRow}>
              <span>{files.length + 1} {files.length + 1 === 1 ? "file" : "files"}</span>
              <span>{(totalBytes / 1024).toFixed(1)} KB used</span>
            </div>
            <div className={styles.storageBarTrack}>
              <div
                className={styles.storageBarFill}
                style={{ width: `${Math.min(100, Math.max(10, (totalBytes / (500 * 1024)) * 100))}%` }}
              />
            </div>
            <div className={`${styles.autoSaveStatus} ${dirty ? styles.autoSaveStatusDirty : ''}`}>
              <span className={`${styles.autoSaveDot} ${dirty ? styles.autoSaveDotDirty : ''}`} />
              <span>{dirty ? 'Unsaved changes' : lastSavedAt ? `Saved at ${lastSavedAt}` : 'Draft synced locally'}</span>
            </div>
          </div>

          {/* Pro Tip Card */}
          <div className={styles.proTipCard}>
            <div className={styles.proTipIconBox}>
              <Lightbulb size={16} />
            </div>
            <div>
              <h4 className={styles.proTipTitle}>Pro Tip</h4>
              <p className={styles.proTipText}>Save multiple files to organize your code and test cases better!</p>
            </div>
          </div>
        </aside>
      )}

      {/* ── DRAGGABLE LEFT RESIZER HANDLE ── */}
      {!filesCollapsed && (
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize My Files panel"
          aria-valuemin={180}
          aria-valuemax={480}
          aria-valuenow={filesWidth}
          tabIndex={0}
          className={`${styles.resizerGrip} ${isDraggingFilesResizer ? styles.resizerGripActive : ''}`}
          onMouseDown={handleMouseDownFilesResizer}
          onKeyDown={(e) => {
            if (e.key === 'ArrowLeft') { e.preventDefault(); setFilesWidth(w => Math.max(180, w - 20)); }
            else if (e.key === 'ArrowRight') { e.preventDefault(); setFilesWidth(w => Math.min(480, w + 20)); }
            else if (e.key === 'Enter') { e.preventDefault(); setFilesCollapsed(true); }
          }}
          title="Drag horizontally or use Arrow keys to resize My Files width"
        >
          <div className={styles.resizerBar} />
        </div>
      )}

      {/* ── CENTER COLUMN: CODE EDITOR & OUTPUT TERMINAL ── */}
        <section className={styles.editorCenterCol}>
          {/* Editor Card */}
          <div className={styles.editorCard}>
            {/* Top Tab Bar */}
            <div className={styles.editorTabBar}>
              <div className={styles.editorTabsLeft}>
                <div className={`${styles.fileTab} ${styles.fileTabActive}`}>
                  <span>{fileTitle || lang?.filename || 'main.py'}</span>
                  <button className={styles.tabCloseBtn} onClick={copyCode} title="Copy code">
                    {copied ? <Check size={12} /> : <Copy size={12} />}
                  </button>
                </div>
                <button
                  className={styles.addTabBtn}
                  onClick={() => setNewFilePrompt(true)}
                  title="New Tab"
                >
                  <Plus size={14} />
                </button>
              </div>

              <div className={styles.editorTabsRight}>
                {dirty ? (
                  <div className={styles.dirtyBadge}>
                    <span className={styles.unsavedDot} />
                    <span>Unsaved changes</span>
                  </div>
                ) : (
                  <div className={styles.autoSavedBadge}>
                    <Check size={11} strokeWidth={3} />
                    <span>{lastSavedAt ? `Saved ${lastSavedAt}` : 'Saved locally'}</span>
                  </div>
                )}
                {confirmReset ? (
                  <div className={styles.resetConfirmWrap}>
                    <span>Reset?</span>
                    <button
                      type="button"
                      className={styles.resetConfirmBtn}
                      onClick={() => {
                        setCode(lang?.starter || '');
                        setConfirmReset(false);
                        setDirty(true);
                        flash('Reset to starter template');
                      }}
                    >
                      Yes
                    </button>
                    <button
                      type="button"
                      className={styles.resetCancelBtn}
                      onClick={() => setConfirmReset(false)}
                    >
                      No
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    className={styles.tabIconAction}
                    title="Reset starter"
                    onClick={() => {
                      if (!lang) return;
                      if (dirty || code !== (lang.starter || '')) {
                        setConfirmReset(true);
                      } else {
                        setCode(lang.starter || '');
                      }
                    }}
                  >
                    <RotateCcw size={14} />
                  </button>
                )}
                <button type="button" className={styles.tabIconAction} title="Download file" onClick={downloadCode}>
                  <Download size={14} />
                </button>
              </div>
            </div>

            {/* Editor Body */}
            <div className={styles.editorWrapper}>
              <CodeEditor
                value={code}
                onChange={handleCodeChange}
                mode={lang?.editor_mode ?? 'plain'}
                lineComment={lang?.line_comment ?? '//'}
                onRun={run}
                ariaLabel="Main Code Editor"
              />
            </div>

            {/* Bottom Status Bar */}
            <div className={styles.editorStatusBar}>
              <div className={styles.editorStatusLeft}>
                <span className={styles.statusPill}>
                  <span className={`${styles.langMonogramBadge} ${styles.langMonogramSm}`} style={getLangBadgeColor(langId)}>
                    {getLangMonogram(langId)}
                  </span>
                  <span>{lang?.label ?? 'Python'}</span>
                </span>
                <span>Ln {cursorLine}, Col {cursorCol}</span>
                <span>Spaces: 4</span>
                <span>UTF-8</span>
              </div>
              <div className={styles.editorStatusRight}>
                <span className={styles.statusPill} title={isBrowserLang ? 'Browser Sandbox Preview' : 'Docker Sandbox Runner'}>
                  <Container size={12} />
                  <span>{isBrowserLang ? 'Browser' : 'Sandbox'}</span>
                </span>
                <button
                  type="button"
                  className={styles.statusBtn}
                  onClick={() => setShortcutsOpen(true)}
                  title="Keyboard Shortcuts"
                >
                  <Keyboard size={12} />
                  <span>Shortcuts</span>
                </button>
              </div>
            </div>
          </div>

          {/* Live Browser Preview (HTML/CSS) */}
          {isBrowserLang && (
            <div className={styles.previewCard}>
              <div className={styles.previewHeader}>
                <div className={styles.previewTitleGroup}>
                  <Globe size={15} color="#7c3aed" />
                  <span>Live Preview</span>
                </div>
                <button
                  type="button"
                  className={styles.previewRefreshBtn}
                  onClick={refreshPreviewNow}
                >
                  <RefreshCw size={12} />
                  <span>Refresh</span>
                </button>
              </div>
              <iframe
                title="Live Preview"
                sandbox="allow-scripts"
                srcDoc={previewSrc ?? ''}
                className={styles.previewFrame}
              />
            </div>
          )}

          {/* Output Terminal Card */}
          <div className={styles.outputTerminalCard}>
            <div className={styles.terminalHeader}>
              <div className={styles.terminalTitleGroup}>
                <Terminal size={15} color="#c4b5fd" />
                <span>Output</span>
              </div>
              <button
                type="button"
                className={styles.terminalClearBtn}
                onClick={() => {
                  setResult(null);
                  setRunError('');
                  setTypedLines([]);
                }}
              >
                <Trash2 size={12} />
                <span>Clear</span>
              </button>
            </div>

            <div className={styles.terminalBody} ref={termBodyRef} tabIndex={0} role="region" aria-label="Execution output terminal">
              {/* Idle state */}
              {!result && !runError && !running && (
                <div style={{ color: '#71717a', fontStyle: 'italic', padding: '12px 0', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Play size={11} />
                  <span>
                    {isBrowserLang ? (
                      <>Edit HTML/CSS above — live preview updates automatically.</>
                    ) : (
                      <>Press <strong style={{ color: '#c4b5fd' }}>Run (Ctrl+Enter)</strong> to execute code — output streams here.</>
                    )}
                  </span>
                </div>
              )}

              {/* Running indicator */}
              {running && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#c4b5fd', padding: '10px 0' }}>
                  <Loader2 size={16} className={styles.spin} />
                  <span>Executing on secure container runner…</span>
                </div>
              )}

              {/* Error banner */}
              {runError && !running && (
                <div style={{ color: '#f87171', padding: '8px 0', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <AlertTriangle size={14} />
                  <span>{runError}</span>
                </div>
              )}

              {/* Command Echo */}
              {result && !running && (
                <div className={styles.termCommandEcho}>
                  <ChevronRight size={13} />
                  <span>Running {fileTitle || lang?.filename || 'main.py'} …</span>
                </div>
              )}

              {/* Typewriter Output Lines with styled Compiler Output (\x01) block */}
              {(() => {
                const compileLines: string[] = [];
                const otherNodes: React.ReactNode[] = [];
                typedLines.forEach((line, i) => {
                  if (typeof line !== 'string') return;
                  if (line.startsWith('\x01')) {
                    compileLines.push(line.slice(1));
                    return;
                  }
                  if (line === '\x04') {
                    otherNodes.push(
                      <div key={i} className={styles.termOutputLine} style={{ color: '#71717a', fontStyle: 'italic' }}>
                        (no output)
                      </div>
                    );
                    return;
                  }
                  const isErr = line.startsWith('\x02');
                  const isMsg = line.startsWith('\x03');
                  const text = isErr || isMsg ? line.slice(1) : line;
                  otherNodes.push(
                    <div
                      key={i}
                      className={`${styles.termOutputLine} ${isErr ? styles.termLineError : ''}`}
                    >
                      {text || '\u00a0'}
                    </div>
                  );
                });
                return (
                  <>
                    {compileLines.length > 0 && (
                      <div className={styles.compileOutputBlock}>
                        <div className={styles.compileOutputHeader}>
                          <AlertTriangle size={12} />
                          <span>Compiler Output</span>
                        </div>
                        <pre className={styles.compileOutputBody}>{compileLines.join('\n')}</pre>
                      </div>
                    )}
                    {otherNodes}
                  </>
                );
              })()}

              {/* Verdict & Metrics (honest — never fake numbers) */}
              {result && typingDone && (
                <div className={styles.processVerdictRow}>
                  <span>
                    Process completed in {result.time_ms != null ? `${(result.time_ms / 1000).toFixed(2)}s` : '—'}
                  </span>
                  <span>
                    {result.memory_kb != null ? `${(result.memory_kb / 1024).toFixed(1)} MB` : '—'} · exit {result.exit_code ?? '—'}
                  </span>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* ── DRAGGABLE RESIZER HANDLE ── */}
        {!inspectorCollapsed && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize Inspector panel"
            aria-valuemin={280}
            aria-valuemax={720}
            aria-valuenow={inspectorWidth}
            tabIndex={0}
            className={`${styles.resizerGrip} ${isDraggingResizer ? styles.resizerGripActive : ''}`}
            onMouseDown={handleMouseDownResizer}
            onKeyDown={(e) => {
              if (e.key === 'ArrowLeft') { e.preventDefault(); setInspectorWidth(w => Math.min(720, w + 20)); }
              else if (e.key === 'ArrowRight') { e.preventDefault(); setInspectorWidth(w => Math.max(280, w - 20)); }
              else if (e.key === 'Enter') { e.preventDefault(); setInspectorCollapsed(true); }
            }}
            title="Drag horizontally or use Arrow keys to resize inspector width"
          >
            <div className={styles.resizerBar} />
          </div>
        )}

        {/* ── RIGHT COLUMN: COLLAPSED DOCK OR RESIZABLE INSPECTOR ── */}
        {inspectorCollapsed ? (
          <div
            className={`${styles.collapsedDock} ${styles.inspectorPaneWrap}`}
            onClick={() => setInspectorCollapsed(false)}
            title="Click to expand Inspector panel"
          >
            <button type="button" className={styles.dockExpandBtn} title="Expand Inspector" aria-label="Expand Inspector panel">
              <ChevronLeft size={16} />
            </button>
            <div className={styles.dockLabel}>
              <span>INSPECTOR</span>
            </div>
            <div className={styles.dockIcons}>
              <Eye size={15} />
              <Layers size={15} />
              <Gauge size={15} />
            </div>
          </div>
        ) : (
          <aside className={`${styles.inspectorRightCol} ${styles.inspectorPaneWrap}`}>
            {/* Multi-Tool Inspector Card */}
            <div className={styles.inspectorCard}>
              <div className={styles.inspectorCardHeader}>
                <div
                  className={styles.inspectorTabsBar}
                  role="tablist"
                  aria-label="Inspector tools"
                  onWheel={(e) => {
                    if (e.deltaY !== 0) e.currentTarget.scrollLeft += e.deltaY;
                  }}
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeRightTab === 'visualization'}
                    className={`${styles.inspectorTabBtn} ${activeRightTab === 'visualization' ? styles.inspectorTabActive : ''}`}
                    onClick={() => setActiveRightTab('visualization')}
                  >
                    <Eye size={14} />
                    <span>Trace</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeRightTab === 'input'}
                    className={`${styles.inspectorTabBtn} ${activeRightTab === 'input' ? styles.inspectorTabActive : ''}`}
                    onClick={() => setActiveRightTab('input')}
                  >
                    <Layers size={14} />
                    <span>Input</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeRightTab === 'performance'}
                    className={`${styles.inspectorTabBtn} ${activeRightTab === 'performance' ? styles.inspectorTabActive : ''}`}
                    onClick={() => setActiveRightTab('performance')}
                  >
                    <Gauge size={14} />
                    <span>Metrics</span>
                  </button>
                </div>

                <div className={styles.inspectorHeaderActions}>
                  <button
                    className={styles.collapseToggleBtn}
                    onClick={() => setInspectorCollapsed(true)}
                    title="Minimize inspector to sidebar dock"
                  >
                    <ChevronRight size={15} />
                  </button>
                </div>
              </div>

              <div className={styles.inspectorTabBody}>
                {/* TAB 1: REAL WORKING STEP-THROUGH VISUALIZATION */}
                {activeRightTab === 'visualization' && (
                  <div>
                    {isBrowserLang ? (
                      <div className={styles.nonPythonVizBox}>
                        <AlertTriangle size={28} color="#c2410c" />
                        <h4>Client-Side Language</h4>
                        <p>Visualizer runs on backend execution languages (Python, C, C++, Java, JavaScript, C#, etc.).</p>
                      </div>
                    ) : (
                      <CodeVisualizer
                        code={debouncedCode}
                        language={lang?.id || 'python'}
                        filename={lang?.filename || 'main.py'}
                        stdin={stdin}
                        embedded={true}
                        runnerEnabled={dockerRunnerEnabled}
                        onExpand={() => setVizOpen(true)}
                      />
                    )}
                  </div>
                )}

                {/* TAB 2: INPUT (STDIN) */}
                {activeRightTab === 'input' && (
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
                      <span style={{ fontSize: 12, fontWeight: 700, color: '#334155' }}>Standard Input (stdin)</span>
                      <button
                        onClick={() => setStdin('')}
                        style={{ background: 'none', border: 'none', color: '#94a3b8', fontSize: 11, cursor: 'pointer' }}
                      >
                        Clear
                      </button>
                    </div>
                    <textarea
                      rows={10}
                      value={stdin}
                      onChange={e => setStdin(e.target.value)}
                      placeholder="Enter input parameters here (one per line) for input() or cin..."
                      style={{
                        width: '100%',
                        padding: 10,
                        borderRadius: 10,
                        border: '1.5px solid #e2e8f0',
                        fontFamily: 'JetBrains Mono, monospace',
                        fontSize: 12,
                        boxSizing: 'border-box',
                      }}
                    />
                    <p style={{ fontSize: 11, color: '#64748b', marginTop: 8 }}>
                      Values typed here will be supplied sequentially to stdin during execution.
                    </p>
                  </div>
                )}

                {/* TAB 3: REAL PERFORMANCE & OPTIMIZATION DIAGNOSTICS */}
                {activeRightTab === 'performance' && (
                  <div>
                    <div className={styles.perfHeaderGroup}>
                      <div className={styles.perfIconBox}>
                        <Gauge size={18} />
                      </div>
                      <div>
                        <h4 className={styles.perfTitle}>Performance &amp; Optimization</h4>
                        <p className={styles.perfSubtitle}>
                          Measured execution latency, memory overhead, and automated complexity diagnostics.
                        </p>
                      </div>
                    </div>

                    {/* Metrics Grid */}
                    <div className={styles.perfMetricsGrid}>
                      <div className={styles.perfMetricCard}>
                        <div className={styles.perfMetricLabel}>
                          <Clock size={12} color="#7c3aed" />
                          <span>Execution Time</span>
                        </div>
                        <div className={styles.perfMetricValue}>
                          {result?.time_ms != null ? `${result.time_ms} ms` : '—'}
                        </div>
                        {result?.time_ms != null && (
                          <div className={result.time_ms < 200 ? styles.perfBadgeSuccess : styles.perfBadgeWarning} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                            {result.time_ms < 150 ? <><Zap size={10} /> Ultra Fast</> : result.time_ms < 1000 ? <><Zap size={10} /> Optimal</> : <><Clock size={10} /> Slow Latency</>}
                          </div>
                        )}
                      </div>

                      <div className={styles.perfMetricCard}>
                        <div className={styles.perfMetricLabel}>
                          <Cpu size={12} color="#10b981" />
                          <span>Memory Overhead</span>
                        </div>
                        <div className={styles.perfMetricValue}>
                          {result?.memory_kb != null
                            ? `${(result.memory_kb / 1024).toFixed(1)} MB`
                            : '—'}
                        </div>
                        {result?.memory_kb != null && (
                          <div className={result.memory_kb < 30 * 1024 ? styles.perfBadgeSuccess : styles.perfBadgeWarning} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                            {result.memory_kb < 30 * 1024 ? (
                              <><span className={`${styles.statusDot} ${styles.statusDotGreen}`} /> Low RAM (&lt;30MB)</>
                            ) : (
                              <><span className={`${styles.statusDot} ${styles.statusDotAmber}`} /> Standard RAM</>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Optimization Diagnostic Card */}
                    <div className={styles.perfOptCard}>
                      <div className={styles.perfOptHeader}>
                        <span style={{ fontSize: 11, fontWeight: 700, color: 'var(--primary-hover)' }}>Optimization Status</span>
                        {optimizationData && (
                          <span
                            className={`${styles.perfVerdictPill} ${
                              optimizationData.status === 'optimized'
                                ? styles.perfVerdictOptimized
                                : optimizationData.status === 'moderate'
                                ? styles.perfVerdictModerate
                                : styles.perfVerdictSuboptimal
                            }`}
                          >
                            {optimizationData.status === 'optimized' ? (
                              <><span className={`${styles.statusDot} ${styles.statusDotGreen}`} /> Well Optimized</>
                            ) : optimizationData.status === 'moderate' ? (
                              <><span className={`${styles.statusDot} ${styles.statusDotAmber}`} /> Moderately Optimized</>
                            ) : (
                              <><span className={`${styles.statusDot} ${styles.statusDotRed}`} /> Needs Optimization</>
                            )}
                          </span>
                        )}
                      </div>

                      <h5 className={styles.perfOptTitle}>{optimizationData?.verdictTitle ?? 'Analysis Ready'}</h5>
                      <p className={styles.perfOptDesc}>{optimizationData?.verdictDesc ?? 'Run your code to evaluate algorithmic complexity.'}</p>

                      <div className={styles.complexityRows}>
                        <div className={styles.complexityRow}>
                          <span className={styles.complexityLabel}>Time Complexity:</span>
                          <span className={styles.complexityVal}>{optimizationData?.estimatedTime ?? 'O(1)'}</span>
                        </div>
                        <div className={styles.complexityRow}>
                          <span className={styles.complexityLabel}>Space Overhead:</span>
                          <span className={styles.complexityVal}>{optimizationData?.estimatedSpace ?? 'O(1)'}</span>
                        </div>
                        <div className={styles.complexityRow}>
                          <span className={styles.complexityLabel}>Loop Construct:</span>
                          <span className={styles.complexityVal}>
                            {optimizationData?.nestedLoops
                              ? 'Nested Iteration (O(n²))'
                              : (optimizationData?.loopCount ?? 0) > 0
                              ? `${optimizationData?.loopCount} Single Loop(s)`
                              : 'None (Constant O(1))'}
                          </span>
                        </div>
                        <div className={styles.complexityRow}>
                          <span className={styles.complexityLabel}>Recursion:</span>
                          <span className={styles.complexityVal}>{optimizationData?.hasRecursion ? 'Detected' : 'None'}</span>
                        </div>
                      </div>
                    </div>

                    {/* Sandbox Resource Limits */}
                    <div className={styles.sandboxConstraintsCard}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <span>Sandbox Time Limit:</span>
                        <strong style={{ color: '#0f172a' }}>2.00s max</strong>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <span>Memory Ceiling:</span>
                        <strong style={{ color: '#0f172a' }}>256 MB max</strong>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <span>Exit Status:</span>
                        <strong style={{ color: result?.success ? '#10b981' : '#f87171' }}>
                          {result ? (result.success ? '0 (Clean Exit)' : `${result.exit_code ?? 'Error'}`) : 'Ready to run'}
                        </strong>
                      </div>
                    </div>

                    {!result && (
                      <button
                        className={styles.generateVizBtn}
                        onClick={run}
                        disabled={running || dockerRunnerEnabled === false}
                        style={{ marginTop: 12, marginBottom: 0 }}
                      >
                        {running ? <Loader2 size={14} className={styles.spin} /> : <Play size={14} fill="currentColor" />}
                        <span>Run Code to Measure Metrics</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>
          </aside>
        )}
      </div>

      {/* ═══════════════════════════════════════════════════════════════════
          4. AI CODING COMPANION DRAWER MODAL (Triggered via Top Toolbar)
          ═══════════════════════════════════════════════════════════════════ */}
      {/* Full AI Assistant Drawer Modal */}
      {aiPopupOpen && (
        <div className={styles.aiModalBackdrop} onClick={() => setAiPopupOpen(false)}>
          <div className={styles.aiDrawerPanel} onClick={e => e.stopPropagation()}>
            <div className={styles.aiDrawerHead}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div className={styles.quoteIconBadge} style={{ width: 34, height: 34 }}>
                  <Bot size={18} />
                </div>
                <div>
                  <h3 style={{ fontSize: 15, fontWeight: 800, margin: 0, color: '#0f172a' }}>NexLab AI Companion</h3>
                  <span style={{ fontSize: 11, color: '#64748b' }}>Powered by Gemini Intelligent Tutor</span>
                </div>
              </div>
              <button className={styles.aiDrawerClose} onClick={() => setAiPopupOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <div className={styles.aiDrawerBody}>
              {aiMessages.map((msg, idx) => (
                <div
                  key={idx}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: msg.role === 'user' ? 'flex-end' : 'flex-start',
                  }}
                >
                  <div
                    style={{
                      maxWidth: '85%',
                      padding: '10px 14px',
                      borderRadius: 14,
                      background: msg.role === 'user' ? '#7c3aed' : '#f8fafc',
                      color: msg.role === 'user' ? '#fff' : '#1e293b',
                      fontSize: 12.5,
                      lineHeight: 1.5,
                      border: msg.role === 'user' ? 'none' : '1px solid #e2e8f0',
                      boxShadow: '0 2px 6px rgba(0,0,0,0.03)',
                    }}
                  >
                    {msg.text}
                  </div>
                  <span style={{ fontSize: 10, color: '#94a3b8', marginTop: 3 }}>{msg.time}</span>
                </div>
              ))}

              {assistBusy && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--primary)', fontSize: 12 }}>
                  <Loader2 size={14} className={styles.spin} />
                  <span>AI is thinking…</span>
                </div>
              )}

              {assistError && !assistBusy && (
                <div role="alert" className={styles.assistErrorBox}>
                  <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 1 }} />
                  <span>{assistError}</span>
                </div>
              )}
            </div>

            <div className={styles.aiDrawerFoot}>
              <div style={{ display: 'flex', gap: 6, marginBottom: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  disabled={Boolean(assistBusy)}
                  onClick={() => askAssist('review', 'Explain how this code works step by step.')}
                  className={`${styles.aiQuickChip} ${styles.aiQuickChipPrimary}`}
                >
                  <Lightbulb size={12} />
                  <span>Explain Code</span>
                </button>
                <button
                  type="button"
                  disabled={Boolean(assistBusy)}
                  onClick={() => askAssist('explain_error', 'Analyze this code for bugs and runtime issues.')}
                  className={`${styles.aiQuickChip} ${styles.aiQuickChipDanger}`}
                >
                  <Bug size={12} />
                  <span>Find Bugs</span>
                </button>
                <button
                  type="button"
                  disabled={Boolean(assistBusy)}
                  onClick={() => askAssist('review', 'Suggest optimizations to improve time and space complexity.')}
                  className={`${styles.aiQuickChip} ${styles.aiQuickChipSuccess}`}
                >
                  <Zap size={12} />
                  <span>Optimize</span>
                </button>
              </div>

              <form
                className={styles.aiChatInputRow}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (question.trim()) askAssist('ask');
                }}
              >
                <input
                  className={styles.aiChatInput}
                  placeholder="Ask a question about your code or algorithms…"
                  value={question}
                  onChange={e => setQuestion(e.target.value)}
                />
                <button
                  type="submit"
                  className={styles.aiSendBtn}
                  disabled={Boolean(assistBusy) || !question.trim()}
                >
                  <Send size={13} />
                </button>
              </form>
            </div>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════
          5. STEP-THROUGH VISUALIZER (ALL LANGUAGES)
          ═══════════════════════════════════════════════════════════════════ */}
      {vizOpen && !isBrowserLang && (
        <CodeVisualizer
          code={code}
          language={lang?.id || 'python'}
          filename={lang?.filename || 'main.py'}
          stdin={stdin}
          runnerEnabled={dockerRunnerEnabled}
          onExit={() => setVizOpen(false)}
        />
      )}

      {/* Keyboard Shortcuts Modal */}
      {shortcutsOpen && (
        <div className={styles.modalBackdrop} onClick={() => setShortcutsOpen(false)}>
          <div
            className={styles.modalCard}
            role="dialog"
            aria-modal="true"
            aria-labelledby="shortcuts-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className={styles.modalHeader}>
              <h3 id="shortcuts-modal-title">
                <Keyboard size={16} color="#7c3aed" />
                <span>Keyboard Shortcuts</span>
              </h3>
              <button
                type="button"
                className={styles.aiDrawerClose}
                onClick={() => setShortcutsOpen(false)}
                aria-label="Close shortcuts dialog"
              >
                <X size={16} />
              </button>
            </div>
            <div className={styles.modalBody}>
              <div className={styles.shortcutRow}>
                <span>Run code / Refresh preview</span>
                <kbd className={styles.shortcutKey}>Ctrl / Cmd + Enter</kbd>
              </div>
              <div className={styles.shortcutRow}>
                <span>Save file to My Files</span>
                <kbd className={styles.shortcutKey}>Ctrl / Cmd + S</kbd>
              </div>
              <div className={styles.shortcutRow}>
                <span>Toggle line comment</span>
                <kbd className={styles.shortcutKey}>Ctrl / Cmd + /</kbd>
              </div>
              <div className={styles.shortcutRow}>
                <span>Close modal</span>
                <kbd className={styles.shortcutKey}>Escape</kbd>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Toast notifications */}
      {toast && (
        <div
          style={{
            position: 'fixed',
            bottom: 24,
            left: 28,
            zIndex: 1000,
            background: toast.err ? '#fef2f2' : '#ecfdf5',
            border: `1.5px solid ${toast.err ? '#fca5a5' : '#a7f3d0'}`,
            color: toast.err ? '#b91c1c' : '#059669',
            padding: '10px 16px',
            borderRadius: 12,
            boxShadow: '0 8px 24px rgba(0,0,0,0.1)',
            fontSize: 13,
            fontWeight: 700,
            display: 'flex',
            alignItems: 'center',
            gap: 8,
          }}
        >
          {toast.err ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
          <span>{toast.msg}</span>
        </div>
      )}
    </Shell>
  );
}
