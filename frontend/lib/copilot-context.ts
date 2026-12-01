'use client';

import { useEffect, useRef, useSyncExternalStore } from 'react';

export type CopilotDisplayMode = 'docked' | 'hover' | 'float';

export interface CopilotScreenContext {
  route?: string;
  page_title?: string;
  experiment_id?: string;
  experiment_title?: string;
  active_page_id?: string;
  active_page_title?: string;
  code?: string;
  language?: string;
  error?: string;
  session_id?: string;
  exam_id?: string;
  section_id?: string;
  selected_student?: string;
  summary?: string;
  [key: string]: any;
}

interface CopilotStoreState {
  displayMode: CopilotDisplayMode;
  sidebarWidth: number;
  screenContext: CopilotScreenContext;
  pendingOpen: { prompt?: string; mode?: 'chat' | 'agent'; nonce: number } | null;
}

const MODE_KEY = 'nexlab_copilot_display_mode';
const WIDTH_KEY = 'nexlab_copilot_width';

function loadInitialMode(): CopilotDisplayMode {
  if (typeof window === 'undefined') return 'docked';
  const saved = window.localStorage.getItem(MODE_KEY);
  if (saved === 'docked' || saved === 'hover' || saved === 'float') return saved;
  return 'docked';
}

function loadInitialWidth(): number {
  if (typeof window === 'undefined') return 390;
  const raw = Number(window.localStorage.getItem(WIDTH_KEY));
  if (Number.isFinite(raw) && raw >= 320 && raw <= 580) return raw;
  return 390;
}

let state: CopilotStoreState = {
  displayMode: 'docked',
  sidebarWidth: 390,
  screenContext: {},
  pendingOpen: null,
};

let hydrated = false;
function ensureHydrated() {
  if (hydrated || typeof window === 'undefined') return;
  hydrated = true;
  state = {
    ...state,
    displayMode: loadInitialMode(),
    sidebarWidth: loadInitialWidth(),
  };
}

const listeners = new Set<() => void>();
let studioRefreshCallback: (() => void) | null = null;

function emit() {
  listeners.forEach((fn) => fn());
}

export function getCopilotState(): CopilotStoreState {
  ensureHydrated();
  return state;
}

export function setCopilotDisplayMode(mode: CopilotDisplayMode) {
  ensureHydrated();
  state = { ...state, displayMode: mode };
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(MODE_KEY, mode);
    } catch {
      /* ignore storage errors */
    }
  }
  emit();
}

export function setCopilotSidebarWidth(width: number) {
  ensureHydrated();
  const clamped = Math.max(320, Math.min(580, Math.round(width)));
  state = { ...state, sidebarWidth: clamped };
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(WIDTH_KEY, String(clamped));
    } catch {
      /* ignore */
    }
  }
  emit();
}

let currentContextOwner: symbol | null = null;

export function setCopilotScreenContext(ctx: CopilotScreenContext, owner?: symbol) {
  ensureHydrated();
  if (owner) currentContextOwner = owner;
  state = { ...state, screenContext: ctx };
  emit();
}

export function clearCopilotScreenContext(owner?: symbol) {
  ensureHydrated();
  if (owner && currentContextOwner && currentContextOwner !== owner) {
    return;
  }
  currentContextOwner = null;
  state = { ...state, screenContext: {} };
  emit();
}

export function openCopilotWithPrompt(prompt?: string, mode?: 'chat' | 'agent') {
  ensureHydrated();
  state = {
    ...state,
    pendingOpen: { prompt, mode, nonce: Date.now() },
  };
  emit();
}

export function consumePendingOpen() {
  if (!state.pendingOpen) return;
  state = { ...state, pendingOpen: null };
  emit();
}

export function registerStudioRefresh(cb: (() => void) | null) {
  studioRefreshCallback = cb;
}

export function triggerStudioRefresh() {
  if (studioRefreshCallback) {
    try {
      studioRefreshCallback();
    } catch {
      /* ignore */
    }
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

const SERVER_SNAPSHOT: CopilotStoreState = {
  displayMode: 'docked',
  sidebarWidth: 390,
  screenContext: {},
  pendingOpen: null,
};

export function useCopilotContextStore(): CopilotStoreState {
  return useSyncExternalStore(subscribe, getCopilotState, () => SERVER_SNAPSHOT);
}

/**
 * Call inside any page or editor (Studio, Compiler, Live Lab, Exam Editor, Grading Hub)
 * to push live screen awareness into the unified Copilot Sidebar.
 */
export function useRegisterCopilotContext(ctx: CopilotScreenContext) {
  const serialized = JSON.stringify(ctx || {});
  const ownerRef = useRef<symbol | null>(null);
  if (!ownerRef.current) {
    ownerRef.current = Symbol('copilot-context-owner');
  }
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const owner = ownerRef.current!;
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }
    timerRef.current = setTimeout(() => {
      timerRef.current = null;
      setCopilotScreenContext(JSON.parse(serialized), owner);
    }, 150);

    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [serialized]);

  useEffect(() => {
    const owner = ownerRef.current!;
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      clearCopilotScreenContext(owner);
    };
  }, []);
}
