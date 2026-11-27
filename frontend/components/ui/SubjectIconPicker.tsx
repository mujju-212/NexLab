'use client';

import React, { useMemo, useRef, useState } from 'react';
import Image from 'next/image';
import { SUBJECT_ICONS, getSubjectIconDef, isCustomSubjectIcon } from '@/lib/subject-icons';
import { institutionService } from '@/services/institution.service';
import { experimentService } from '@/services/experiment.service';
import {
  Check,
  Sparkles,
  ChevronDown,
  Upload,
  Search,
  Loader2,
  ImagePlus,
  X,
  AlertCircle,
} from 'lucide-react';

interface SubjectIconPickerProps {
  value?: string;
  onChange: (iconIdOrUrl: string) => void;
  label?: string;
  uploadScope?: 'institution' | 'instructor';
}

const ACCEPTED_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
const MAX_FILE_BYTES = 5 * 1024 * 1024;

export default function SubjectIconPicker({
  value = 'datastruct',
  onChange,
  label = 'Subject 3D Icon & Theme',
  uploadScope = 'institution',
}: SubjectIconPickerProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [pickerTab, setPickerTab] = useState<'library' | 'upload'>('library');
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const currentIcon = getSubjectIconDef(value);
  const isCustom = isCustomSubjectIcon(value);

  const categories = useMemo(
    () => [
      { id: 'all', label: `All (${SUBJECT_ICONS.length})` },
      { id: 'Core CS', label: 'Core CS' },
      { id: 'Systems & Networks', label: 'Systems' },
      { id: 'AI & Data', label: 'AI & Data' },
      { id: 'Development & Cloud', label: 'Dev & Cloud' },
      { id: 'Engineering', label: 'Engineering' },
      { id: 'Applied Sciences', label: 'Sciences' },
      { id: 'Design & Business', label: 'Design & Biz' },
    ],
    []
  );

  const filteredIcons = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return SUBJECT_ICONS.filter(icon => {
      if (selectedCategory !== 'all' && icon.category !== selectedCategory) return false;
      if (!q) return true;
      return (
        icon.name.toLowerCase().includes(q) ||
        icon.category.toLowerCase().includes(q) ||
        icon.tags.some(t => t.toLowerCase().includes(q))
      );
    });
  }, [selectedCategory, searchTerm]);

  const handleFileUpload = async (file: File) => {
    setUploadError(null);
    if (!ACCEPTED_TYPES.has(file.type)) {
      setUploadError('Only PNG, JPG, WebP, or GIF images are supported.');
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setUploadError('Image must be 5 MB or smaller.');
      return;
    }

    setUploading(true);
    try {
      const res =
        uploadScope === 'instructor'
          ? await experimentService.uploadSubjectIcon(file)
          : await institutionService.uploadSubjectIcon(file);
      if (res?.url) {
        onChange(res.url);
        setIsOpen(false);
      } else {
        setUploadError('Upload succeeded but no image URL was returned.');
      }
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { error?: string } }; message?: string })?.response?.data?.error ||
        (err as { message?: string })?.message ||
        'Could not upload custom icon. Please try again.';
      setUploadError(msg);
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  return (
    <div style={{ marginBottom: 16 }}>
      {label && (
        <label
          style={{
            display: 'block',
            fontSize: 12.5,
            fontWeight: 700,
            color: '#334155',
            marginBottom: 6,
          }}
        >
          {label}
        </label>
      )}

      {/* Selected Preview Box & Toggle Button */}
      <div
        role="button"
        tabIndex={0}
        onClick={() => setIsOpen(!isOpen)}
        onKeyDown={e => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setIsOpen(!isOpen);
          }
        }}
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '10px 14px',
          background: 'linear-gradient(135deg, rgba(255, 255, 255, 0.95), rgba(248, 250, 252, 0.9))',
          border: isOpen ? '1.5px solid #7c3aed' : '1.5px solid #e2e8f0',
          borderRadius: 12,
          cursor: 'pointer',
          boxShadow: isOpen ? '0 0 0 3px rgba(124, 58, 237, 0.12)' : '0 1px 3px rgba(0,0,0,0.03)',
          transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
          <div
            style={{
              position: 'relative',
              width: 44,
              height: 44,
              borderRadius: 10,
              overflow: 'hidden',
              boxShadow: '0 4px 12px rgba(0,0,0,0.12)',
              border: '1.5px solid rgba(255,255,255,0.8)',
              background: '#0f172a',
              flexShrink: 0,
            }}
          >
            <Image
              src={currentIcon.src}
              alt={currentIcon.name}
              fill
              unoptimized={Boolean(currentIcon.isCustom)}
              style={{ objectFit: 'cover' }}
              sizes="44px"
            />
          </div>

          <div style={{ minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
              <span style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>
                {currentIcon.name}
              </span>
              <span
                style={{
                  fontSize: 10.5,
                  fontWeight: 700,
                  color: isCustom ? '#0f766e' : '#7c3aed',
                  background: isCustom ? '#f0fdfa' : '#f5f3ff',
                  padding: '2px 7px',
                  borderRadius: 6,
                }}
              >
                {currentIcon.category}
              </span>
            </div>
            <p style={{ margin: '2px 0 0 0', fontSize: 11.5, color: '#64748b' }}>
              Choose from {SUBJECT_ICONS.length} studio 3D icons or upload your own logo
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#64748b', flexShrink: 0 }}>
          <span style={{ fontSize: 12, fontWeight: 600, color: '#7c3aed' }}>
            {isOpen ? 'Close' : 'Choose Icon'}
          </span>
          <ChevronDown
            size={18}
            style={{
              transform: isOpen ? 'rotate(180deg)' : 'none',
              transition: 'transform 0.2s ease',
            }}
          />
        </div>
      </div>

      {/* Expanded Picker */}
      {isOpen && (
        <div
          style={{
            marginTop: 10,
            padding: 16,
            background: '#ffffff',
            border: '1.5px solid #e2e8f0',
            borderRadius: 14,
            boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.08), 0 8px 10px -6px rgba(0, 0, 0, 0.04)',
          }}
        >
          {/* Mode Switcher: Library vs Custom Upload */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 8,
              marginBottom: 12,
              flexWrap: 'wrap',
            }}
          >
            <div
              style={{
                display: 'inline-flex',
                background: '#f1f5f9',
                padding: 3,
                borderRadius: 9,
                gap: 2,
              }}
            >
              <button
                type="button"
                onClick={() => setPickerTab('library')}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: 12,
                  fontWeight: 700,
                  padding: '6px 12px',
                  borderRadius: 7,
                  border: 'none',
                  cursor: 'pointer',
                  background: pickerTab === 'library' ? '#ffffff' : 'transparent',
                  color: pickerTab === 'library' ? '#7c3aed' : '#64748b',
                  boxShadow: pickerTab === 'library' ? '0 1px 3px rgba(15,23,42,0.08)' : 'none',
                }}
              >
                <Sparkles size={13} /> 3D Library ({SUBJECT_ICONS.length})
              </button>
              <button
                type="button"
                onClick={() => {
                  setPickerTab('upload');
                  setUploadError(null);
                }}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: 12,
                  fontWeight: 700,
                  padding: '6px 12px',
                  borderRadius: 7,
                  border: 'none',
                  cursor: 'pointer',
                  background: pickerTab === 'upload' ? '#ffffff' : 'transparent',
                  color: pickerTab === 'upload' ? '#7c3aed' : '#64748b',
                  boxShadow: pickerTab === 'upload' ? '0 1px 3px rgba(15,23,42,0.08)' : 'none',
                }}
              >
                <Upload size={13} /> Upload Custom
              </button>
            </div>

            {isCustom && (
              <button
                type="button"
                onClick={() => onChange('datastruct')}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 4,
                  fontSize: 11.5,
                  fontWeight: 600,
                  color: '#64748b',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: 7,
                  padding: '4px 9px',
                  cursor: 'pointer',
                }}
              >
                <X size={12} /> Reset to Preset
              </button>
            )}
          </div>

          {pickerTab === 'library' ? (
            <>
              {/* Search + Categories */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 12 }}>
                <div style={{ position: 'relative' }}>
                  <Search
                    size={14}
                    style={{
                      position: 'absolute',
                      left: 11,
                      top: '50%',
                      transform: 'translateY(-50%)',
                      color: '#94a3b8',
                    }}
                  />
                  <input
                    type="text"
                    value={searchTerm}
                    onChange={e => setSearchTerm(e.target.value)}
                    placeholder={`Search ${SUBJECT_ICONS.length} icons (e.g. VLSI, Cybersecurity, ML, Civil)...`}
                    style={{
                      width: '100%',
                      padding: '8px 12px 8px 32px',
                      fontSize: 12.5,
                      borderRadius: 9,
                      border: '1.5px solid #e2e8f0',
                      outline: 'none',
                      color: '#0f172a',
                      background: '#f8fafc',
                    }}
                  />
                </div>

                <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                  {categories.map(cat => (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => setSelectedCategory(cat.id)}
                      style={{
                        fontSize: 11,
                        fontWeight: 600,
                        padding: '4px 9px',
                        borderRadius: 6,
                        border: 'none',
                        cursor: 'pointer',
                        background: selectedCategory === cat.id ? '#7c3aed' : '#f1f5f9',
                        color: selectedCategory === cat.id ? '#ffffff' : '#64748b',
                        transition: 'all 0.15s ease',
                      }}
                    >
                      {cat.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* 3D Icons Grid */}
              {filteredIcons.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '24px 12px', color: '#64748b', fontSize: 12.5 }}>
                  No icons match &ldquo;{searchTerm}&rdquo;. Try another keyword or switch to{' '}
                  <button
                    type="button"
                    onClick={() => setPickerTab('upload')}
                    style={{
                      background: 'none',
                      border: 'none',
                      color: '#7c3aed',
                      fontWeight: 700,
                      cursor: 'pointer',
                      padding: 0,
                      textDecoration: 'underline',
                    }}
                  >
                    Upload Custom
                  </button>
                  .
                </div>
              ) : (
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fill, minmax(118px, 1fr))',
                    gap: 10,
                    maxHeight: 300,
                    overflowY: 'auto',
                    paddingRight: 4,
                  }}
                >
                  {filteredIcons.map(iconDef => {
                    const isSelected = iconDef.id === value;
                    return (
                      <div
                        key={iconDef.id}
                        onClick={() => {
                          onChange(iconDef.id);
                          setIsOpen(false);
                        }}
                        style={{
                          position: 'relative',
                          display: 'flex',
                          flexDirection: 'column',
                          alignItems: 'center',
                          padding: 10,
                          borderRadius: 12,
                          border: isSelected ? '2px solid #7c3aed' : '1.5px solid #f1f5f9',
                          background: isSelected ? '#f5f3ff' : '#ffffff',
                          cursor: 'pointer',
                          transition: 'all 0.15s cubic-bezier(0.16, 1, 0.3, 1)',
                          boxShadow: isSelected ? '0 4px 14px rgba(124, 58, 237, 0.2)' : '0 1px 3px rgba(0,0,0,0.03)',
                        }}
                        onMouseEnter={e => {
                          if (!isSelected) {
                            e.currentTarget.style.borderColor = '#cbd5e1';
                            e.currentTarget.style.transform = 'translateY(-2px)';
                          }
                        }}
                        onMouseLeave={e => {
                          if (!isSelected) {
                            e.currentTarget.style.borderColor = '#f1f5f9';
                            e.currentTarget.style.transform = 'none';
                          }
                        }}
                      >
                        {isSelected && (
                          <div
                            style={{
                              position: 'absolute',
                              top: 6,
                              right: 6,
                              width: 18,
                              height: 18,
                              borderRadius: '50%',
                              background: '#7c3aed',
                              color: '#fff',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              zIndex: 2,
                            }}
                          >
                            <Check size={11} strokeWidth={3} />
                          </div>
                        )}

                        <div
                          style={{
                            position: 'relative',
                            width: 56,
                            height: 56,
                            borderRadius: 10,
                            overflow: 'hidden',
                            marginBottom: 8,
                            background: '#0f172a',
                            boxShadow: '0 4px 10px rgba(0,0,0,0.15)',
                          }}
                        >
                          <Image
                            src={iconDef.src}
                            alt={iconDef.name}
                            fill
                            style={{ objectFit: 'cover' }}
                            sizes="56px"
                          />
                        </div>

                        <span
                          style={{
                            fontSize: 11,
                            fontWeight: 700,
                            color: isSelected ? '#7c3aed' : '#1e293b',
                            textAlign: 'center',
                            lineHeight: 1.25,
                          }}
                        >
                          {iconDef.name}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          ) : (
            /* Custom Upload Panel */
            <div>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif"
                style={{ display: 'none' }}
                onChange={e => {
                  const f = e.target.files?.[0];
                  if (f) handleFileUpload(f);
                }}
              />

              <div
                onDragOver={e => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={e => {
                  e.preventDefault();
                  setDragActive(false);
                  const f = e.dataTransfer.files?.[0];
                  if (f) handleFileUpload(f);
                }}
                onClick={() => !uploading && fileInputRef.current?.click()}
                style={{
                  border: dragActive ? '2px dashed #7c3aed' : '2px dashed #cbd5e1',
                  background: dragActive ? '#f5f3ff' : '#f8fafc',
                  borderRadius: 12,
                  padding: '24px 16px',
                  textAlign: 'center',
                  cursor: uploading ? 'wait' : 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                {uploading ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                    <Loader2 size={28} color="#7c3aed" style={{ animation: 'spin 1s linear infinite' }} />
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#0f172a' }}>
                      Uploading custom icon...
                    </span>
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 }}>
                    <div
                      style={{
                        width: 44,
                        height: 44,
                        borderRadius: 12,
                        background: '#ede9fe',
                        color: '#7c3aed',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        marginBottom: 4,
                      }}
                    >
                      <ImagePlus size={22} />
                    </div>
                    <span style={{ fontSize: 13.5, fontWeight: 700, color: '#0f172a' }}>
                      Click to upload or drag &amp; drop a subject logo
                    </span>
                    <span style={{ fontSize: 11.5, color: '#64748b' }}>
                      Square PNG, JPG, WebP, or GIF recommended · Max 5 MB
                    </span>
                  </div>
                )}
              </div>

              {uploadError && (
                <div
                  style={{
                    marginTop: 10,
                    padding: '8px 12px',
                    borderRadius: 8,
                    background: '#fef2f2',
                    border: '1px solid #fecaca',
                    color: '#dc2626',
                    fontSize: 12,
                    fontWeight: 600,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                  }}
                >
                  <AlertCircle size={14} /> {uploadError}
                </div>
              )}

              {isCustom && (
                <div
                  style={{
                    marginTop: 12,
                    padding: '10px 12px',
                    borderRadius: 10,
                    background: '#f0fdfa',
                    border: '1px solid #ccfbf1',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 10,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div
                      style={{
                        position: 'relative',
                        width: 40,
                        height: 40,
                        borderRadius: 8,
                        overflow: 'hidden',
                        background: '#0f172a',
                        flexShrink: 0,
                      }}
                    >
                      <Image
                        src={currentIcon.src}
                        alt="Custom subject icon"
                        fill
                        unoptimized
                        style={{ objectFit: 'cover' }}
                        sizes="40px"
                      />
                    </div>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 700, color: '#0f766e' }}>
                        Active Custom Logo
                      </div>
                      <div style={{ fontSize: 11, color: '#64748b' }}>
                        Saved with this subject when you submit
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    style={{
                      fontSize: 11.5,
                      fontWeight: 700,
                      color: '#7c3aed',
                      background: '#ffffff',
                      border: '1px solid #ddd6fe',
                      borderRadius: 7,
                      padding: '5px 10px',
                      cursor: 'pointer',
                    }}
                  >
                    Replace
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
