'use client';

/**
 * ContentStudio.tsx — Full-width Pre-Lab Content Studio authoring canvas.
 * AI authoring is handled exclusively by the unified docked Copilot Sidebar
 * via `useRegisterCopilotContext`, `registerStudioRefresh`, and `openCopilotWithPrompt`.
 */
import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  Plus, Eye, EyeOff, X, Trash2, ChevronLeft, ChevronRight,
  Sparkles, Clock, Save, Send, BookOpen, Globe, Layers, CheckCircle2, Settings,
  ArrowLeftRight, Check,
} from 'lucide-react';
import type { CompilerLanguage } from '@/services/execution.service';
import { instructorService } from '@/services/instructor.service';
import { experimentService } from '@/services/experiment.service';
import {
  PALETTE, BLOCK_META, metaFor, type BlockType, type ContentBlock,
} from './blocks';
import StudioCell, { type SaveState } from './StudioCell';
import CellPreview from './CellPreview';
import { openCopilotWithPrompt, registerStudioRefresh, useRegisterCopilotContext } from '@/lib/copilot-context';
import s from './studio.module.css';
import shared from '@/app/instructor/shared.module.css';

interface Props {
  experimentId: string;
  languages: CompilerLanguage[];
  onToast?: (msg: string) => void;
  onCount?: (n: number) => void;
  onSaved?: () => void;
}

type Patch = { title?: string; content_data?: Record<string, unknown>; page_id?: string | null };

interface ContentPage {
  id: string | null;
  title: string;
  display_order: number;
  modules: ContentBlock[];
  release_at?: string | null;
  is_live?: boolean;
}

interface ExpMeta {
  id: string;
  title: string;
  subject_name?: string;
  difficulty_level?: number;
  time_limit_sec?: number;
  concept_tags?: string[];
  is_published?: boolean;
  content_dirty?: boolean;
  content_published_at?: string | null;
}

function formatPageSubtitle(page: ContentPage): string {
  if (page.id === null) {
    return 'Default introduction page — customize title or schedule in Page Settings.';
  }
  if (page.release_at) {
    try {
      const dt = new Date(page.release_at);
      if (!Number.isNaN(dt.getTime())) {
        return `Scheduled release · ${dt.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}`;
      }
    } catch { /* fall through */ }
  }
  if (page.is_live) {
    return 'Live to students when this experiment is published.';
  }
  return 'Draft page — toggle "Make page live" in Page Settings when ready.';
}

export default function ContentStudio({ experimentId, languages, onToast, onCount, onSaved }: Props) {
  const queryClient = useQueryClient();
  const [pages, setPages] = useState<ContentPage[]>([]);
  const [activePageId, setActivePageId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saveState, setSaveState] = useState<Record<string, SaveState>>({});
  const [paletteAt, setPaletteAt] = useState<{ pageId: string | null; index: number } | null>(null);
  const [preview, setPreview] = useState(false);
  const [expMeta, setExpMeta] = useState<ExpMeta | null>(null);
  const [dirty, setDirty] = useState(false);
  const [lastSavedText, setLastSavedText] = useState('All changes saved');
  const [reorderingPages, setReorderingPages] = useState(false);

  // Page Settings Modal state
  const [pageSettingsTarget, setPageSettingsTarget] = useState<ContentPage | null>(null);
  const [settingsTitle, setSettingsTitle] = useState('');
  const [settingsIsLive, setSettingsIsLive] = useState(false);
  const [settingsReleaseAt, setSettingsReleaseAt] = useState('');

  // Confirm dialog state
  const [confirm, setConfirm] = useState<{ message: string; onConfirm: () => void } | null>(null);

  // Push live Content Studio awareness into the unified docked Copilot Sidebar
  useRegisterCopilotContext({
    page_title: expMeta?.title ? `Studio · ${expMeta.title}` : 'Experiment Content Studio',
    experiment_id: experimentId,
    experiment_title: expMeta?.title || '',
    active_page_id: activePageId || undefined,
    active_page_title: pages.find(p => p.id === activePageId)?.title || undefined,
    blocks_count: pages.find(p => p.id === activePageId)?.modules?.length || 0,
    concept_tags: expMeta?.concept_tags || [],
  });

  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const pending = useRef<Record<string, Patch>>({});
  const activePageIdRef = useRef<string | null>(null);
  activePageIdRef.current = activePageId;

  // Load experiment metadata for header
  const loadExpMeta = useCallback(() => {
    experimentService.getById(experimentId)
      .then((res) => { const r = res as ExpMeta | null; if (r) { setExpMeta(r); setDirty(!!r.content_dirty); } })
      .catch(() => {
        experimentService.listMine().then((res) => {
          const list = (res ?? []) as ExpMeta[];
          const found = list.find(e => e.id === experimentId);
          if (found) { setExpMeta(found); setDirty(!!found.content_dirty); }
        }).catch(() => {});
      });
  }, [experimentId]);

  useEffect(() => { loadExpMeta(); }, [loadExpMeta]);

  const load = useCallback(async () => {
    try {
      const d = await instructorService.listContent(experimentId);
      const pageList = (d.pages ?? []) as ContentPage[];
      setPages(pageList);
      if (pageList.length > 0 && !pageList.find(p => p.id === activePageIdRef.current)) {
        setActivePageId(pageList[0].id);
      }
    } catch { setPages([]); }
    finally { setLoading(false); }
  }, [experimentId]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { registerStudioRefresh(load); return () => registerStudioRefresh(null); }, [load]);

  const activePage = pages.find(p => p.id === activePageId);
  const modules = activePage?.modules ?? [];
  const totalBlocks = pages.reduce((sum, p) => sum + p.modules.length, 0);

  useEffect(() => { onCount?.(totalBlocks); }, [totalBlocks, onCount]);

  useEffect(() => {
    const t = timers.current, pend = pending.current;
    return () => {
      Object.values(t).forEach(clearTimeout);
      Object.entries(pend).forEach(([id, payload]) => {
        instructorService.updateContentModule(experimentId, id, payload).catch(() => {});
      });
    };
  }, [experimentId]);

  const setSave = (id: string, v: SaveState) => {
    setSaveState(m => ({ ...m, [id]: v }));
    if (v === 'saved') {
      setLastSavedText(`Saved ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`);
    }
  };

  const flush = useCallback(async (id: string) => {
    const payload = pending.current[id];
    delete pending.current[id];
    if (!payload) return;
    try {
      await instructorService.updateContentModule(experimentId, id, payload);
      setSave(id, 'saved');
      setDirty(true);
    } catch {
      setSave(id, 'idle');
      onToast?.('Save failed — please retry.');
    }
  }, [experimentId, onToast]);

  const patch = useCallback((id: string, p: Patch) => {
    setPages(ps => ps.map(page => ({
      ...page,
      modules: page.modules.map(m => m.id === id ? { ...m, ...p } : m),
    })));
    pending.current[id] = { ...(pending.current[id] ?? {}), ...p };
    setSave(id, 'saving');
    clearTimeout(timers.current[id]);
    timers.current[id] = setTimeout(() => flush(id), 700);
  }, [flush]);

  const onChangeTitle = (id: string, title: string) => patch(id, { title });
  const onChangeData = (id: string, content_data: Record<string, unknown>) => patch(id, { content_data });

  // ── Page CRUD, Reorder & Settings ─────────────────────────────────────────
  const addPage = async () => {
    try {
      const order = pages.filter(p => p.id !== null).length;
      const { page } = await instructorService.addPage(experimentId, {
        title: `Page ${pages.length + 1}`,
        display_order: order,
      });
      const newPage: ContentPage = {
        id: page.id, title: page.title, display_order: page.display_order,
        modules: [], release_at: page.release_at ?? null, is_live: page.is_live ?? false,
      };
      setPages(ps => [...ps, newPage]);
      setActivePageId(page.id);
      setDirty(true);
      onToast?.('New page added ✓');
    } catch {
      onToast?.('Failed to add page.');
    }
  };

  const movePageOrder = async (pageId: string, dir: -1 | 1) => {
    const persisted = pages.filter((p): p is ContentPage & { id: string } => p.id !== null);
    const defaultPages = pages.filter(p => p.id === null);
    const idx = persisted.findIndex(p => p.id === pageId);
    const targetIdx = idx + dir;
    if (idx < 0 || targetIdx < 0 || targetIdx >= persisted.length) return;

    const reordered = [...persisted];
    [reordered[idx], reordered[targetIdx]] = [reordered[targetIdx], reordered[idx]];
    const updatedPersisted = reordered.map((p, i) => ({ ...p, display_order: i }));
    setPages([...updatedPersisted, ...defaultPages]);

    try {
      await instructorService.reorderPages(experimentId, updatedPersisted.map(p => p.id));
      setDirty(true);
      onToast?.('Page order saved ✓');
    } catch {
      onToast?.('Failed to reorder pages.');
      load();
    }
  };

  const openPageSettings = (p: ContentPage) => {
    setPageSettingsTarget(p);
    setSettingsTitle((p.id === null && p.title === 'Default') ? 'Introduction' : p.title);
    setSettingsIsLive(p.is_live ?? true);
    setSettingsReleaseAt(p.release_at ? p.release_at.slice(0, 16) : '');
  };

  const savePageSettings = async () => {
    if (!pageSettingsTarget) return;
    try {
      if (pageSettingsTarget.id === null) {
        const { page } = await instructorService.addPage(experimentId, {
          title: settingsTitle || 'Introduction',
          display_order: 0,
          is_live: settingsIsLive,
          release_at: settingsReleaseAt ? new Date(settingsReleaseAt).toISOString() : null,
        });
        if (pageSettingsTarget.modules.length > 0) {
          for (const mod of pageSettingsTarget.modules) {
            await instructorService.updateContentModule(experimentId, mod.id, { page_id: page.id }).catch(() => {});
          }
        }
        await load();
        setActivePageId(page.id);
      } else {
        const { page } = await instructorService.updatePage(experimentId, pageSettingsTarget.id, {
          title: settingsTitle,
          is_live: settingsIsLive,
          release_at: settingsReleaseAt ? new Date(settingsReleaseAt).toISOString() : null,
        });
        setPages(ps => ps.map(p => p.id === page.id ? { ...p, ...page } : p));
      }
      setDirty(true);
      onToast?.('Page settings updated ✓');
    } catch {
      onToast?.('Failed to save page settings.');
    } finally {
      setPageSettingsTarget(null);
    }
  };

  const deletePage = async (pageId: string | null) => {
    if (pageId == null) return;
    if (pages.length === 1) { onToast?.('Cannot delete the only page.'); return; }
    setConfirm({
      message: 'Delete this page? Its blocks will be moved to the Default page.',
      onConfirm: async () => {
        try {
          await instructorService.deletePage(experimentId, pageId);
          await load();
          setDirty(true);
          onToast?.('Page deleted');
        } catch { onToast?.('Failed to delete page.'); }
      },
    });
  };

  // ── Block CRUD ─────────────────────────────────────────────────────────────
  const createAndPlace = async (
    type: string,
    title: string,
    content_data: Record<string, unknown>,
    targetPageId: string | null,
    targetPos: number,
    copyQuestionsFrom?: string,
  ) => {
    const { module: newMod } = await instructorService.addContentModule(experimentId, {
      module_type: type as BlockType,
      title,
      content_data,
      page_id: targetPageId,
      position: targetPos,
      ...(copyQuestionsFrom ? { copy_questions_from: copyQuestionsFrom } : {}),
    });
    setPages(ps => {
      const targetExists = ps.some(page => page.id === targetPageId);
      if (!targetExists) {
        return [...ps, {
          id: targetPageId,
          title: targetPageId === null ? 'Default' : 'Page',
          display_order: targetPageId === null ? -1 : ps.length,
          modules: [newMod as ContentBlock],
        }];
      }
      return ps.map(page => {
        if (page.id !== targetPageId) return page;
        const next = [...page.modules];
        const clamped = Math.max(0, Math.min(targetPos, next.length));
        next.splice(clamped, 0, newMod as ContentBlock);
        return { ...page, modules: next };
      });
    });
    setDirty(true);
    return newMod;
  };

  const addBlock = async (type: BlockType, pageId: string | null, pos: number) => {
    setPaletteAt(null);
    const meta = BLOCK_META[type];
    try {
      await createAndPlace(type, meta.defaultTitle, meta.defaultData(), pageId, pos);
      onToast?.(`Added ${meta.label} block ✓`);
    } catch (e: unknown) {
      const x = e as { response?: { data?: { error?: string } } };
      onToast?.(x?.response?.data?.error ?? `Could not add ${meta.label}.`);
    }
  };

  const duplicate = async (block: ContentBlock, pageId: string | null) => {
    const page = pages.find(p => p.id === pageId);
    const idx = page?.modules.findIndex(m => m.id === block.id) ?? -1;
    try {
      await createAndPlace(
        block.module_type,
        `${block.title} (copy)`,
        { ...(block.content_data ?? {}) },
        pageId,
        idx + 1,
        block.module_type === 'quiz' ? block.id : undefined,
      );
      onToast?.('Block duplicated ✓');
    } catch { onToast?.('Failed to duplicate block.'); }
  };

  const remove = async (block: ContentBlock) => {
    const name = block.title || metaFor(block.module_type).label;
    setConfirm({
      message: `Delete "${name}"? This action cannot be undone.`,
      onConfirm: async () => {
        try {
          await instructorService.deleteContentModule(experimentId, block.id);
          setPages(ps => ps.map(page => ({
            ...page,
            modules: page.modules.filter(m => m.id !== block.id),
          })));
          setDirty(true);
          onToast?.('Block deleted ✓');
        } catch { onToast?.('Failed to delete block.'); }
      },
    });
  };

  const move = async (pageId: string | null, index: number, dir: -1 | 1) => {
    const page = pages.find(p => p.id === pageId);
    if (!page) return;
    const j = index + dir;
    if (j < 0 || j >= page.modules.length) return;
    const next = [...page.modules];
    [next[index], next[j]] = [next[j], next[index]];
    setPages(ps => ps.map(p => p.id === pageId ? { ...p, modules: next } : p));
    try {
      await instructorService.reorderContent(experimentId, next.map(m => m.id));
      setDirty(true);
    } catch {
      onToast?.('Reorder failed.');
      load();
    }
  };

  const moveToPage = async (block: ContentBlock, fromPageId: string | null, toPageId: string | null, toIndex: number) => {
    try {
      await instructorService.updateContentModule(experimentId, block.id, { page_id: toPageId });
      setPages(ps => {
        const without = ps.map(page =>
          page.id === fromPageId
            ? { ...page, modules: page.modules.filter(m => m.id !== block.id) }
            : page
        );
        const moved = { ...block, page_id: toPageId };
        return without.map(page => {
          if (page.id !== toPageId) return page;
          const mods = [...page.modules];
          mods.splice(toIndex, 0, moved);
          return { ...page, modules: mods };
        });
      });
      setDirty(true);
      onToast?.('Block moved to target page ✓');
    } catch {
      onToast?.('Failed to move block to page.');
    }
  };

  // ── UI Sub-components ──────────────────────────────────────────────────────
  const PaletteGrid = ({ onPick }: { onPick: (t: BlockType) => void }) => (
    <div>
      {PALETTE.map(group => (
        <div key={group.group} style={{ marginBottom: 10 }}>
          <div className={s.paletteGroup}>{group.group}</div>
          <div className={s.paletteGrid}>
            {group.types.map(type => {
              const m = BLOCK_META[type];
              const Icon = m.icon;
              return (
                <button key={type} className={s.paletteBtn} onClick={() => onPick(type)}>
                  <span className={s.paletteIcon}><Icon size={15} /></span>
                  <span style={{ minWidth: 0 }}>
                    <span className={s.paletteName}>{m.label}</span>
                    <span className={s.paletteHint}>{(m as { description?: string; hint?: string }).description || (m as { hint?: string }).hint || ''}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );

  const InsertBar = ({ pos }: { pos: number }) => {
    const open = paletteAt && paletteAt.pageId === activePageId && paletteAt.index === pos;
    if (open) {
      return (
        <div className={s.palette}>
          <div className={shared.sectionHeader} style={{ marginBottom: 8 }}>
            <span className={shared.sectionTitle} style={{ fontSize: 13 }}>Insert a block</span>
            <button className={s.iconBtn} onClick={() => setPaletteAt(null)} title="Close"><X size={15} /></button>
          </div>
          <PaletteGrid onPick={type => addBlock(type, activePageId, pos)} />
        </div>
      );
    }
    return (
      <div className={s.insert}>
        <button className={s.insertLine} onClick={() => setPaletteAt({ pageId: activePageId, index: pos })}>
          <Plus size={13} /> Insert block
        </button>
      </div>
    );
  };

  if (loading) return <p className={shared.sectionSub}>Loading content studio…</p>;

  const otherPages = pages
    .filter(p => p.id !== activePageId)
    .map(p => ({
      id: p.id,
      title: (p.id === null && p.title === 'Default') ? 'Introduction (Default)' : p.title,
    }));

  const persistedPages = pages.filter((p): p is ContentPage & { id: string } => p.id !== null);

  return (
    <div className={s.studio}>

      {/* ══ TOP METADATA & ACTIONS BANNER ══ */}
      <div className={s.topBanner}>
        <div className={s.breadcrumbRow}>
          <a href="/instructor/experiments" className={s.breadcrumbLink}>Instructor</a>
          <span>&rsaquo;</span>
          <a href="/instructor/experiments" className={s.breadcrumbLink}>Experiments</a>
          <span>&rsaquo;</span>
          <span style={{ color: '#0f172a', fontWeight: 700 }}>{expMeta?.title || 'Experiment'}</span>
          <span>&rsaquo;</span>
          <span style={{ color: '#7c3aed', fontWeight: 700 }}>Content Studio</span>
        </div>

        <div className={s.expHeaderRow}>
          <div className={s.titleGroup}>
            <h1 className={s.expTitle}>
              {expMeta?.title || 'Untitled Experiment'}
              {expMeta?.is_published ? (
                <span className={s.statusBadgePublished}>✓ Published</span>
              ) : (
                <span className={s.statusBadgeDraft}>○ Draft</span>
              )}
              {expMeta?.is_published && dirty && (
                <span className={s.statusPillEdits}>● edits pending</span>
              )}
            </h1>
            <p className={s.expSubtitle}>
              Create rich, interactive pre-lab content. Use blocks to add theory, code, media, quizzes, assignments, and viva prep.
            </p>
          </div>

          <div className={s.headerActions}>
            {expMeta?.is_published ? (
              dirty ? (
                <span className={s.statusBadgeDraft} title="Students still see the last published version. Click Republish to push your saved edits live.">
                  ● Unpublished changes
                </span>
              ) : (
                <span className={s.statusBadgePublished} title="Students see the latest version.">
                  <CheckCircle2 size={13} /> Up to date
                </span>
              )
            ) : (
              <span className={s.saveDraftBtn} style={{ cursor: 'default' }} title="Not published yet — invisible to students. Edits auto-save as a draft.">
                <Save size={14} /> Draft · auto-saving
              </span>
            )}

            {!preview && (
              <button
                className={s.aiAssistHeaderBtn}
                onClick={() => openCopilotWithPrompt(
                  expMeta?.title
                    ? `Help me generate or refine studio content blocks for ${expMeta.title}`
                    : 'Help me generate studio content blocks for this experiment',
                  'agent',
                )}
              >
                <Sparkles size={14} /> AI Copilot
              </button>
            )}

            <button className={s.previewBtn} onClick={() => setPreview(!preview)}>
              <Eye size={14} /> {preview ? 'Back to Editor' : 'Preview as Student'}
            </button>

            {!preview && (expMeta?.is_published ? (
              <>
                {dirty && (
                  <button
                    className={s.republishBtn}
                    onClick={async () => {
                      try {
                        await experimentService.republish(experimentId);
                        onToast?.('Republished — students now see your latest changes ✓');
                        setDirty(false);
                        setExpMeta({ ...expMeta, is_published: true, content_dirty: false });
                        queryClient.invalidateQueries({ queryKey: ['instructor', 'experiment', { id: experimentId }] });
                        queryClient.invalidateQueries({ queryKey: ['instructor', 'experiments'] });
                        onSaved?.();
                      } catch { onToast?.('Failed to republish.'); }
                    }}
                    title="Push your saved drafts live to students"
                  >
                    <Send size={14} /> Republish changes
                  </button>
                )}
                <button
                  className={s.unpublishBtn}
                  onClick={async () => {
                    try {
                      await experimentService.setPublished(experimentId, false);
                      onToast?.('Experiment Unpublished ✓');
                      setExpMeta({ ...expMeta, is_published: false });
                      queryClient.invalidateQueries({ queryKey: ['instructor', 'experiment', { id: experimentId }] });
                      queryClient.invalidateQueries({ queryKey: ['instructor', 'experiments'] });
                      onSaved?.();
                    } catch { onToast?.('Failed to unpublish.'); }
                  }}
                >
                  <EyeOff size={14} /> Unpublish
                </button>
              </>
            ) : (
              <button
                className={s.publishBtn}
                onClick={async () => {
                  try {
                    await experimentService.setPublished(experimentId, true);
                    onToast?.('Experiment Published successfully! 🎉');
                    setDirty(false);
                    if (expMeta) setExpMeta({ ...expMeta, is_published: true, content_dirty: false });
                    queryClient.invalidateQueries({ queryKey: ['instructor', 'experiment', { id: experimentId }] });
                    queryClient.invalidateQueries({ queryKey: ['instructor', 'experiments'] });
                    onSaved?.();
                  } catch (err: any) {
                    const msg = err?.response?.data?.error || 'Failed to publish.';
                    onToast?.(msg);
                  }
                }}
              >
                <Send size={14} /> Publish Experiment
              </button>
            ))}
          </div>
        </div>

        <div className={s.metaRow}>
          <span className={s.metaChip}><BookOpen size={14} color="#7c3aed" /> {expMeta?.subject_name || 'Lab Experiment'}</span>
          <span>•</span>
          <span className={s.metaChip}><Layers size={14} color="#0891b2" /> Level {expMeta?.difficulty_level ?? 1}</span>
          <span>•</span>
          <span className={s.metaChip} title="Per-run code execution time limit (seconds) — not the exam/attempt duration"><Clock size={14} color="#059669" /> {expMeta?.time_limit_sec ?? 10}s run limit</span>
          {expMeta?.concept_tags && expMeta.concept_tags.length > 0 && (
            <>
              <span>•</span>
              <span className={s.metaChip}><Globe size={14} color="#7c3aed" /> {expMeta.concept_tags.join(', ')}</span>
            </>
          )}
          <span>•</span>
          <span className={s.metaChip} style={{ color: '#16a34a' }}>✓ {lastSavedText}</span>
        </div>
      </div>

      {/* ══ FULL-WIDTH STUDIO CANVAS (unified AI lives in the docked Copilot Sidebar) ══ */}
      <div className={s.studioMainLayout}>
        <div className={s.canvasCol}>

          {/* PAGES STEPPER SECTION CARD */}
          <div className={s.pagesCard}>
            <div className={s.pagesCardHeader}>
              <div className={s.pagesTitleGroup}>
                <h3 className={s.pagesTitle}>Pages</h3>
                <p className={s.pagesSub}>Organize your experiment into logical pages or sections.</p>
              </div>
              {!preview && persistedPages.length > 1 && (
                <button
                  className={`${s.reorderBtn} ${reorderingPages ? s.reorderBtnActive : ''}`}
                  onClick={() => setReorderingPages(v => !v)}
                >
                  {reorderingPages ? <Check size={13} /> : <ArrowLeftRight size={13} />}
                  {reorderingPages ? 'Done Reordering' : 'Reorder Pages'}
                </button>
              )}
            </div>

            <div className={s.pageCardsRow}>
              {pages.map((p, idx) => {
                const isActive = p.id === activePageId;
                const displayTitle = (p.id === null && p.title === 'Default') ? 'Introduction' : p.title;
                const persistedIdx = p.id !== null ? persistedPages.findIndex(pp => pp.id === p.id) : -1;
                return (
                  <div
                    key={p.id ?? `default-${idx}`}
                    className={`${s.pageCardItem} ${isActive ? s.pageCardActive : ''}`}
                    onClick={() => setActivePageId(p.id)}
                  >
                    <div className={s.pageNumBadge}>{idx + 1}</div>
                    <div className={s.pageCardMeta}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span className={s.pageCardTitle}>{displayTitle}</span>
                        {p.id !== null && (
                          <span style={{
                            fontSize: 10, fontWeight: 700, padding: '1px 6px', borderRadius: 999,
                            background: p.is_live ? '#dcfce7' : '#f1f5f9',
                            color: p.is_live ? '#15803d' : '#64748b',
                            border: `1px solid ${p.is_live ? '#86efac' : '#cbd5e1'}`,
                            flexShrink: 0,
                          }}>
                            {p.is_live ? 'Live' : 'Draft'}
                          </span>
                        )}
                      </div>
                      <span className={s.pageCardBlocks}>{p.modules.length} {p.modules.length === 1 ? 'block' : 'blocks'}</span>
                    </div>
                    {!preview && reorderingPages && p.id !== null ? (
                      <div className={s.pageReorderControls} onClick={e => e.stopPropagation()}>
                        <button
                          className={s.iconBtn}
                          disabled={persistedIdx <= 0}
                          onClick={() => movePageOrder(p.id!, -1)}
                          title="Move page earlier"
                          aria-label={`Move ${displayTitle} earlier`}
                        >
                          <ChevronLeft size={14} />
                        </button>
                        <button
                          className={s.iconBtn}
                          disabled={persistedIdx < 0 || persistedIdx >= persistedPages.length - 1}
                          onClick={() => movePageOrder(p.id!, 1)}
                          title="Move page later"
                          aria-label={`Move ${displayTitle} later`}
                        >
                          <ChevronRight size={14} />
                        </button>
                      </div>
                    ) : !preview ? (
                      <button
                        className={s.iconBtn}
                        onClick={e => {
                          e.stopPropagation();
                          openPageSettings(p);
                        }}
                        title="Page Settings"
                        aria-label={`Page settings for ${displayTitle}`}
                      >
                        <Settings size={14} />
                      </button>
                    ) : null}
                  </div>
                );
              })}

              {!preview && (
                <button className={s.addPageCardBtn} onClick={addPage}>
                  <Plus size={15} /> Add Page
                </button>
              )}
            </div>
          </div>

          {/* ACTIVE PAGE DETAIL HEADER */}
          {activePage && (
            <div className={s.activePageHeader}>
              <div className={s.activePageTitleGroup}>
                <div className={s.activePageBadge}>
                  {pages.findIndex(p => p.id === activePageId) + 1}
                </div>
                <div>
                  <h3 className={s.activePageTitle}>
                    {(activePage.id === null && activePage.title === 'Default') ? 'Introduction' : activePage.title}
                  </h3>
                  <p className={s.activePageSub}>{formatPageSubtitle(activePage)}</p>
                </div>
              </div>

              <div className={s.activePageStats}>
                <span>{modules.length} {modules.length === 1 ? 'block' : 'blocks'}</span>
                {!preview && (
                  <button
                    className={s.pageSettingsBtn}
                    onClick={() => openPageSettings(activePage)}
                  >
                    <Settings size={13} /> Page Settings
                  </button>
                )}
              </div>
            </div>
          )}

          {/* PREVIEW MODE OR EDIT MODE */}
          {preview ? (
            <div>
              <div className={s.pvNote}>
                <Eye size={14} /> Student View Preview Mode — code execution, media, and quizzes are interactive.
              </div>
              {modules.length === 0 ? (
                <p className={shared.sectionSub}>This page has no blocks yet.</p>
              ) : modules.map(m => (
                <CellPreview key={m.id} block={m} />
              ))}
            </div>
          ) : (
            <div className={s.blocksList}>
              {modules.length === 0 ? (
                <div className={s.palette}>
                  <div className={s.empty}>
                    <div className={s.emptyIcon}>📄</div>
                    <p className={shared.sectionSub} style={{ marginTop: 0 }}>This page is empty. Add a block to begin:</p>
                  </div>
                  <PaletteGrid onPick={type => addBlock(type, activePageId, 0)} />
                </div>
              ) : (
                <>
                  {modules.map((m, i) => (
                    <Fragment key={m.id}>
                      <InsertBar pos={i} />
                      <StudioCell
                        block={m} index={i} total={modules.length}
                        save={saveState[m.id] ?? 'idle'} languages={languages}
                        experimentId={experimentId}
                        onChangeTitle={onChangeTitle} onChangeData={onChangeData}
                        onMove={(idx, dir) => move(activePageId, idx, dir)}
                        onDuplicate={b => duplicate(b, activePageId)} onDelete={remove}
                        canMoveToPage={otherPages.length > 0}
                        otherPages={otherPages}
                        onMoveToPage={toPageId => moveToPage(m, activePageId, toPageId, 0)}
                      />
                    </Fragment>
                  ))}
                  <InsertBar pos={modules.length} />
                </>
              )}

              <div className={s.addBlockBtnBar}>
                <button
                  className={s.addBlockFullBtn}
                  onClick={() => setPaletteAt({ pageId: activePageId, index: modules.length })}
                >
                  <Plus size={16} /> Add Content Block
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ══ PAGE SETTINGS MODAL ══ */}
      {pageSettingsTarget && (
        <div className={s.modalOverlay} onClick={() => setPageSettingsTarget(null)}>
          <div className={s.modalBox} onClick={e => e.stopPropagation()}>
            <div className={s.modalHeader}>
              <h3 className={s.modalTitle}>Page Settings</h3>
              <button className={s.iconBtn} onClick={() => setPageSettingsTarget(null)}>
                <X size={16} />
              </button>
            </div>

            <div className={s.modalBody}>
              <div className={s.field}>
                <span className={s.fieldLabel}>Page Title</span>
                <input
                  type="text"
                  className={shared.input}
                  value={settingsTitle}
                  onChange={e => setSettingsTitle(e.target.value)}
                  placeholder="e.g. 1. Introduction"
                />
              </div>

              <label className={s.check} style={{ margin: '8px 0' }}>
                <input
                  type="checkbox"
                  checked={settingsIsLive}
                  onChange={e => setSettingsIsLive(e.target.checked)}
                />
                Make page live to students immediately
              </label>

              <div className={s.field}>
                <span className={s.fieldLabel}>Scheduled Release (optional)</span>
                <input
                  type="datetime-local"
                  className={shared.input}
                  value={settingsReleaseAt}
                  onChange={e => setSettingsReleaseAt(e.target.value)}
                />
              </div>
            </div>

            <div className={s.modalFooter}>
              {pageSettingsTarget.id !== null && (
                <button
                  className={`${shared.secondaryBtn} ${s.confirmDanger}`}
                  style={{ marginRight: 'auto' }}
                  onClick={() => {
                    const id = pageSettingsTarget.id;
                    setPageSettingsTarget(null);
                    deletePage(id);
                  }}
                >
                  <Trash2 size={14} /> Delete Page
                </button>
              )}
              <button className={shared.secondaryBtn} onClick={() => setPageSettingsTarget(null)}>
                Cancel
              </button>
              <button className={shared.primaryBtn} onClick={savePageSettings}>
                <Save size={14} /> Save Changes
              </button>
            </div>
          </div>
        </div>
      )}

      {/* CONFIRM DELETE MODAL OVERLAY */}
      {confirm && (
        <div className={s.confirmOverlay} onClick={() => setConfirm(null)}>
          <div className={s.confirmBox} onClick={e => e.stopPropagation()}>
            <p className={s.confirmMsg}>{confirm.message}</p>
            <div className={s.confirmActions}>
              <button className={shared.secondaryBtn} onClick={() => setConfirm(null)}>Cancel</button>
              <button
                className={`${shared.primaryBtn} ${s.confirmDanger}`}
                onClick={() => { const fn = confirm.onConfirm; setConfirm(null); fn(); }}
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
