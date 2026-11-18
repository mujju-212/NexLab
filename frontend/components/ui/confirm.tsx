'use client';

import React, { useEffect, useId, useState } from 'react';
import { AlertTriangle, MessageSquare } from 'lucide-react';

/**
 * Promise-based styled replacement for native browser confirm/prompt dialogs.
 * Mounted globally via <AppConfirmDialog /> in Providers so every route is covered.
 */

export interface ConfirmOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  /** Danger actions render a red confirm button. */
  danger?: boolean;
  variant?: 'danger' | 'primary';
}

export interface PromptOptions extends ConfirmOptions {
  label?: string;
  placeholder?: string;
  defaultValue?: string;
  required?: boolean;
  multiline?: boolean;
  maxLength?: number;
  inputType?: 'text' | 'password';
}

type PendingRequest =
  | {
      mode: 'confirm';
      opts: ConfirmOptions;
      resolve: (ok: boolean) => void;
    }
  | {
      mode: 'prompt';
      opts: PromptOptions;
      resolve: (value: string | null) => void;
    };

let activeListener: ((req: PendingRequest) => void) | null = null;

export function confirmDialog(opts: ConfirmOptions): Promise<boolean> {
  return new Promise<boolean>((resolve) => {
    if (activeListener) {
      activeListener({ mode: 'confirm', opts, resolve });
    } else {
      console.error('[AppConfirmDialog] No dialog host mounted; cancelling confirmDialog.');
      resolve(false);
    }
  });
}

export function promptDialog(opts: PromptOptions): Promise<string | null> {
  return new Promise<string | null>((resolve) => {
    if (activeListener) {
      activeListener({ mode: 'prompt', opts, resolve });
    } else {
      console.error('[AppConfirmDialog] No dialog host mounted; cancelling promptDialog.');
      resolve(null);
    }
  });
}

export function AppConfirmDialog() {
  const [req, setReq] = useState<PendingRequest | null>(null);
  const [inputValue, setInputValue] = useState('');
  const titleId = useId();
  const descId = useId();
  const inputId = useId();

  useEffect(() => {
    activeListener = (next) => {
      setInputValue(next.mode === 'prompt' ? (next.opts.defaultValue ?? '') : '');
      setReq(next);
    };
    return () => {
      activeListener = null;
    };
  }, []);

  const cancel = () => {
    if (!req) return;
    if (req.mode === 'confirm') {
      req.resolve(false);
    } else {
      req.resolve(null);
    }
    setReq(null);
  };

  const submit = () => {
    if (!req) return;
    if (req.mode === 'confirm') {
      req.resolve(true);
      setReq(null);
      return;
    }
    const trimmed = inputValue.trim();
    if (req.opts.required && !trimmed) return;
    req.resolve(trimmed);
    setReq(null);
  };

  useEffect(() => {
    if (!req) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        cancel();
      } else if (e.key === 'Enter' && req.mode === 'prompt' && !req.opts.multiline) {
        if (!req.opts.required || inputValue.trim()) {
          e.preventDefault();
          submit();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  if (!req) return null;

  const isDanger = req.opts.variant === 'danger' || Boolean(req.opts.danger);
  const isPrompt = req.mode === 'prompt';
  const promptOpts = isPrompt ? req.opts : null;
  const submitDisabled = Boolean(promptOpts?.required && !inputValue.trim());

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      aria-describedby={req.opts.message ? descId : undefined}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 12000,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 20,
        background: 'rgba(15,10,30,.55)',
        backdropFilter: 'blur(2px)',
      }}
      onClick={cancel}
    >
      <div
        style={{
          width: '100%',
          maxWidth: 420,
          background: '#fff',
          borderRadius: 16,
          padding: '24px 22px',
          boxShadow: '0 24px 60px rgba(0,0,0,0.35)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
          <div
            style={{
              width: 38,
              height: 38,
              borderRadius: 11,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
              background: isDanger ? 'rgba(239,68,68,.1)' : 'rgba(124,58,237,.1)',
              color: isDanger ? '#ef4444' : '#7c3aed',
            }}
          >
            {isPrompt && !isDanger ? <MessageSquare size={18} /> : <AlertTriangle size={19} />}
          </div>
          <h2 id={titleId} style={{ margin: 0, fontSize: 16.5, fontWeight: 800, color: '#0f172a' }}>
            {req.opts.title}
          </h2>
        </div>

        {req.opts.message && (
          <p id={descId} style={{ margin: '0 0 16px', fontSize: 13.5, lineHeight: 1.5, color: '#64748b' }}>
            {req.opts.message}
          </p>
        )}

        {isPrompt && promptOpts && (
          <div style={{ marginBottom: 18 }}>
            {promptOpts.label && (
              <label
                htmlFor={inputId}
                style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 6 }}
              >
                {promptOpts.label}
                {promptOpts.required ? <span style={{ color: '#ef4444' }}> *</span> : null}
              </label>
            )}
            {promptOpts.multiline ? (
              <textarea
                id={inputId}
                rows={3}
                autoFocus
                maxLength={promptOpts.maxLength ?? 500}
                placeholder={promptOpts.placeholder || ''}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: 10,
                  border: '1px solid #cbd5e1',
                  fontSize: 13.5,
                  color: '#0f172a',
                  boxSizing: 'border-box',
                  resize: 'vertical',
                }}
              />
            ) : (
              <input
                id={inputId}
                type={promptOpts.inputType ?? 'text'}
                autoFocus
                maxLength={promptOpts.maxLength ?? 300}
                placeholder={promptOpts.placeholder || ''}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: 10,
                  border: '1px solid #cbd5e1',
                  fontSize: 13.5,
                  color: '#0f172a',
                  boxSizing: 'border-box',
                }}
              />
            )}
          </div>
        )}

        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
          <button
            type="button"
            onClick={cancel}
            style={{
              padding: '9px 16px',
              borderRadius: 9,
              border: '1px solid #e2e8f0',
              background: '#fff',
              color: '#334155',
              fontSize: 13.5,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            {req.opts.cancelLabel || 'Cancel'}
          </button>
          <button
            type="button"
            autoFocus={!isPrompt}
            disabled={submitDisabled}
            onClick={submit}
            style={{
              padding: '9px 18px',
              borderRadius: 9,
              border: 'none',
              background: isDanger
                ? 'linear-gradient(135deg,#ef4444,#dc2626)'
                : 'linear-gradient(135deg,#7c3aed,#9333ea)',
              color: '#fff',
              fontSize: 13.5,
              fontWeight: 700,
              cursor: submitDisabled ? 'not-allowed' : 'pointer',
              opacity: submitDisabled ? 0.55 : 1,
            }}
          >
            {req.opts.confirmLabel || 'Confirm'}
          </button>
        </div>
      </div>
    </div>
  );
}
