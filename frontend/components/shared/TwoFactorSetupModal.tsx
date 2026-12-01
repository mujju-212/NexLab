'use client';

import React, { useState } from 'react';
import { ShieldCheck, Copy, Check, X, KeyRound, Loader2, AlertCircle } from 'lucide-react';
import { authService } from '@/services/auth.service';
import { toast } from '@/components/ui/toast';

interface TwoFactorSetupModalProps {
  open: boolean;
  secret: string;
  otpauthUri: string;
  onClose: () => void;
  onVerified: () => void;
}

export default function TwoFactorSetupModal({
  open,
  secret,
  otpauthUri,
  onClose,
  onVerified,
}: TwoFactorSetupModalProps) {
  const [code, setCode] = useState('');
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedField, setCopiedField] = useState<'secret' | 'uri' | null>(null);

  if (!open) return null;

  const copyText = async (value: string, field: 'secret' | 'uri') => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
      toast.success(field === 'secret' ? 'Setup key copied to clipboard.' : 'Authenticator URI copied.');
    } catch {
      toast.error('Could not copy automatically — select and copy manually.');
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = code.replace(/\D/g, '').slice(0, 6);
    if (clean.length !== 6) {
      setError('Enter the 6-digit code from your authenticator app.');
      return;
    }
    setVerifying(true);
    setError(null);
    try {
      await authService.verify2FASetup(clean);
      toast.success('Two-factor authentication is now enabled.');
      setCode('');
      onVerified();
      onClose();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { error?: string } } })?.response?.data?.error ||
        'Invalid 6-digit verification code. Please try again.';
      setError(msg);
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="twofa-setup-title"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 1000,
        background: 'rgba(15, 23, 42, 0.55)',
        backdropFilter: 'blur(4px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: '100%',
          maxWidth: 460,
          background: '#ffffff',
          borderRadius: 16,
          border: '1px solid #e2e8f0',
          boxShadow: '0 24px 60px rgba(15, 23, 42, 0.22)',
          padding: 24,
          color: '#0f172a',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12, marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: 10,
                background: '#f5f3ff',
                color: '#7c3aed',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <ShieldCheck size={20} />
            </div>
            <div>
              <h3 id="twofa-setup-title" style={{ margin: 0, fontSize: 16, fontWeight: 700, color: '#0f172a' }}>
                Set Up Authenticator 2FA
              </h3>
              <p style={{ margin: '2px 0 0', fontSize: 12.5, color: '#64748b' }}>
                Use Google Authenticator, Authy, 1Password, or any TOTP app.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            style={{
              background: 'transparent',
              border: 'none',
              color: '#64748b',
              cursor: 'pointer',
              padding: 4,
              borderRadius: 6,
            }}
          >
            <X size={18} />
          </button>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
              <span style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', color: '#475569' }}>
                1. Manual Setup Key (Base32)
              </span>
              <button
                type="button"
                onClick={() => copyText(secret, 'secret')}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 5,
                  fontSize: 12,
                  fontWeight: 600,
                  color: '#7c3aed',
                  background: '#f5f3ff',
                  border: '1px solid #ddd6fe',
                  borderRadius: 6,
                  padding: '3px 8px',
                  cursor: 'pointer',
                }}
              >
                {copiedField === 'secret' ? <Check size={13} /> : <Copy size={13} />}
                <span>{copiedField === 'secret' ? 'Copied' : 'Copy Key'}</span>
              </button>
            </div>
            <code
              style={{
                display: 'block',
                fontFamily: 'monospace',
                fontSize: 13.5,
                fontWeight: 700,
                letterSpacing: '0.12em',
                color: '#5b21b6',
                wordBreak: 'break-all',
                userSelect: 'all',
              }}
            >
              {secret}
            </code>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
              <span style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', color: '#475569' }}>
                Authenticator URI (otpauth://)
              </span>
              <button
                type="button"
                onClick={() => copyText(otpauthUri, 'uri')}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 5,
                  fontSize: 12,
                  fontWeight: 600,
                  color: '#475569',
                  background: '#ffffff',
                  border: '1px solid #cbd5e1',
                  borderRadius: 6,
                  padding: '3px 8px',
                  cursor: 'pointer',
                }}
              >
                {copiedField === 'uri' ? <Check size={13} /> : <Copy size={13} />}
                <span>{copiedField === 'uri' ? 'Copied' : 'Copy URI'}</span>
              </button>
            </div>
            <div
              style={{
                fontFamily: 'monospace',
                fontSize: 11,
                color: '#64748b',
                wordBreak: 'break-all',
                maxHeight: 54,
                overflowY: 'auto',
              }}
            >
              {otpauthUri}
            </div>
          </div>

          <form onSubmit={handleVerify} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <label
                htmlFor="twofa-verify-code"
                style={{ display: 'block', fontSize: 12.5, fontWeight: 600, color: '#334155', marginBottom: 6 }}
              >
                2. Enter the 6-digit code from your authenticator app
              </label>
              <div style={{ position: 'relative' }}>
                <KeyRound
                  size={15}
                  style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8' }}
                />
                <input
                  id="twofa-verify-code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  placeholder="000000"
                  maxLength={6}
                  value={code}
                  onChange={(e) => {
                    setCode(e.target.value.replace(/\D/g, '').slice(0, 6));
                    if (error) setError(null);
                  }}
                  style={{
                    width: '100%',
                    padding: '10px 12px 10px 36px',
                    borderRadius: 10,
                    border: '1px solid #cbd5e1',
                    fontSize: 16,
                    fontFamily: 'monospace',
                    letterSpacing: '0.25em',
                    color: '#0f172a',
                    boxSizing: 'border-box',
                  }}
                  autoFocus
                />
              </div>
            </div>

            {error && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  padding: '8px 12px',
                  borderRadius: 8,
                  background: '#fef2f2',
                  border: '1px solid #fecaca',
                  color: '#b91c1c',
                  fontSize: 12.5,
                }}
              >
                <AlertCircle size={15} />
                <span>{error}</span>
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
              <button
                type="button"
                onClick={onClose}
                style={{
                  padding: '9px 14px',
                  borderRadius: 8,
                  border: '1px solid #cbd5e1',
                  background: '#ffffff',
                  color: '#334155',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={verifying || code.length !== 6}
                style={{
                  padding: '9px 16px',
                  borderRadius: 8,
                  border: 'none',
                  background: verifying || code.length !== 6 ? '#a78bfa' : '#7c3aed',
                  color: '#ffffff',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: verifying || code.length !== 6 ? 'not-allowed' : 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                }}
              >
                {verifying ? <Loader2 size={14} className="animate-spin" /> : <ShieldCheck size={14} />}
                <span>{verifying ? 'Verifying…' : 'Verify & Enable 2FA'}</span>
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
