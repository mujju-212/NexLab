'use client';

import React from 'react';
import { Code2 } from 'lucide-react';

export function CourseIcon({ slug, language, size = 38 }: { slug: string; language?: string; size?: number }) {
  const s = slug.toLowerCase();
  const l = (language || '').toLowerCase();

  // 1. Algorithm Basics (Connected node graph) — check before generic python fallback
  if (s.includes('algo') || s.includes('algorithm')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <circle cx="24" cy="10" r="5" fill="#38bdf8" stroke="#0284c7" strokeWidth="2.5"/>
        <circle cx="10" cy="36" r="5" fill="#60a5fa" stroke="#2563eb" strokeWidth="2.5"/>
        <circle cx="38" cy="36" r="5" fill="#a78bfa" stroke="#7c3aed" strokeWidth="2.5"/>
        <circle cx="24" cy="26" r="4.5" fill="#9333ea" stroke="#7e22ce" strokeWidth="2"/>
        <line x1="24" y1="15" x2="24" y2="21.5" stroke="#38bdf8" strokeWidth="2.5" strokeLinecap="round"/>
        <line x1="20.5" y1="28.5" x2="13.5" y2="33" stroke="#60a5fa" strokeWidth="2.5" strokeLinecap="round"/>
        <line x1="27.5" y1="28.5" x2="34.5" y2="33" stroke="#a78bfa" strokeWidth="2.5" strokeLinecap="round"/>
      </svg>
    );
  }

  // 2. Data Structures & DSA (Isometric 3D colored blocks) — check before generic python fallback
  if (s.includes('data-structure') || (s.includes('dsa') && !s.includes('problem-solving'))) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        {/* Top cube */}
        <polygon points="24,6 34,11 24,16 14,11" fill="#34d399"/>
        <polygon points="14,11 24,16 24,25 14,20" fill="#059669"/>
        <polygon points="24,16 34,11 34,20 24,25" fill="#10b981"/>
        {/* Bottom left cube */}
        <polygon points="14,24 24,29 14,34 4,29" fill="#38bdf8"/>
        <polygon points="4,29 14,34 14,42 4,37" fill="#0284c7"/>
        <polygon points="14,34 24,29 24,37 14,42" fill="#0ea5e9"/>
        {/* Bottom right cube */}
        <polygon points="34,24 44,29 34,34 24,29" fill="#a78bfa"/>
        <polygon points="24,29 34,34 34,42 24,37" fill="#6d28d9"/>
        <polygon points="34,34 44,29 44,37 34,42" fill="#7c3aed"/>
      </svg>
    );
  }

  // 3. Machine Learning Lab (Regression line + data points) — before generic 'lab' rule
  if (s.includes('machine-learning') || s.includes('ml-lab')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <line x1="8" y1="38" x2="40" y2="38" stroke="#cbd5e1" strokeWidth="2.5" strokeLinecap="round"/>
        <line x1="8" y1="38" x2="8" y2="10" stroke="#cbd5e1" strokeWidth="2.5" strokeLinecap="round"/>
        <line x1="11" y1="34" x2="39" y2="13" stroke="#7c3aed" strokeWidth="2.5" strokeLinecap="round"/>
        <circle cx="15" cy="29" r="3.5" fill="#38bdf8" stroke="#0284c7" strokeWidth="1.5"/>
        <circle cx="22" cy="29" r="3.5" fill="#a78bfa" stroke="#7c3aed" strokeWidth="1.5"/>
        <circle cx="26" cy="21" r="3.5" fill="#34d399" stroke="#059669" strokeWidth="1.5"/>
        <circle cx="34" cy="18" r="3.5" fill="#f59e0b" stroke="#d97706" strokeWidth="1.5"/>
        <circle cx="35" cy="11" r="3" fill="#ec4899" stroke="#db2777" strokeWidth="1.5"/>
      </svg>
    );
  }

  // 4. Artificial Intelligence (Connected neural node graph) — before generic 'lab' rule
  if (s.includes('artificial-intelligence') || s.includes('intelligence') || s.includes('ai-')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <circle cx="24" cy="24" r="7" fill="#7c3aed"/>
        <circle cx="12" cy="14" r="4" fill="#38bdf8"/>
        <circle cx="36" cy="14" r="4" fill="#ec4899"/>
        <circle cx="12" cy="34" r="4" fill="#34d399"/>
        <circle cx="36" cy="34" r="4" fill="#f59e0b"/>
        <line x1="24" y1="24" x2="12" y2="14" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="36" y2="14" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="12" y2="34" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="36" y2="34" stroke="#7c3aed" strokeWidth="2"/>
      </svg>
    );
  }

  // 5. Object Oriented Programming (Class hierarchy diagram)
  if (s.includes('oop') || s.includes('object-oriented')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <rect x="14" y="6" width="20" height="12" rx="3" fill="#7c3aed"/>
        <line x1="17" y1="12" x2="31" y2="12" stroke="#ddd6fe" strokeWidth="2" strokeLinecap="round"/>
        <line x1="24" y1="18" x2="24" y2="25" stroke="#94a3b8" strokeWidth="2"/>
        <line x1="12" y1="25" x2="36" y2="25" stroke="#94a3b8" strokeWidth="2"/>
        <line x1="12" y1="25" x2="12" y2="30" stroke="#94a3b8" strokeWidth="2"/>
        <line x1="36" y1="25" x2="36" y2="30" stroke="#94a3b8" strokeWidth="2"/>
        <rect x="5" y="30" width="14" height="12" rx="3" fill="#0ea5e9"/>
        <rect x="29" y="30" width="14" height="12" rx="3" fill="#10b981"/>
        <line x1="8" y1="36" x2="16" y2="36" stroke="#e0f2fe" strokeWidth="1.8" strokeLinecap="round"/>
        <line x1="32" y1="36" x2="40" y2="36" stroke="#d1fae5" strokeWidth="1.8" strokeLinecap="round"/>
      </svg>
    );
  }

  // 6. Python (Python Foundations, Python Basics, Python Lab, Python Advanced)
  if (s.includes('python') || l === 'python') {
    return (
      <svg width={size} height={size} viewBox="0 0 128 128" fill="none">
        <path d="M63.5 12C42.8 12 44.2 21 44.2 21L44.3 30.3H64.2V33.2H36.3C22.6 33.2 12.8 44.9 12.8 58.7C12.8 74.8 20.8 73.2 28.5 73.2H34.4V64.9C34.4 53.6 43.8 44.5 55.4 44.5H74.4C83.5 44.5 90.9 37 90.9 27.8V17.9C90.9 17.9 84.1 12 63.5 12ZM52.4 20.4C55.7 20.4 58.3 23 58.3 26.3C58.3 29.5 55.7 32.1 52.4 32.1C49.2 32.1 46.5 29.5 46.5 26.3C46.5 23 49.2 20.4 52.4 20.4Z" fill="#3776AB"/>
        <path d="M64.5 116C85.2 116 83.8 107 83.8 107L83.7 97.7H63.8V94.8H91.7C105.4 94.8 115.2 83.1 115.2 69.3C115.2 53.2 107.2 54.8 99.5 54.8H93.6V63.1C93.6 74.4 84.2 83.5 72.6 83.5H53.6C44.5 83.5 37.1 91 37.1 100.2V110.1C37.1 110.1 43.9 116 64.5 116ZM75.6 107.6C72.3 107.6 69.7 105 69.7 101.7C69.7 98.5 72.3 95.9 75.6 95.9C78.8 95.9 81.5 98.5 81.5 101.7C81.5 105 78.8 107.6 75.6 107.6Z" fill="#FFD43B"/>
      </svg>
    );
  }

  // 7. Generic Virtual Lab fallback (Erlenmeyer science flask)
  if (s.includes('lab') || s.includes('flask') || s.includes('simulation')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <path d="M21 8H27V16L37 34C38.5 36.8 36.5 40 33.3 40H14.7C11.5 40 9.5 36.8 11 34L21 16V8Z" fill="#fef08a" stroke="#ca8a04" strokeWidth="2.5" strokeLinejoin="round"/>
        <path d="M14.5 32L17.5 27C19.5 29 23 29 25 27C27 29 30.5 29 33.5 32L34.5 34C35.2 35.3 34.2 37 32.7 37H15.3C13.8 37 12.8 35.3 13.5 34L14.5 32Z" fill="#eab308"/>
        <circle cx="20" cy="32" r="1.5" fill="#ffffff"/>
        <circle cx="27" cy="30" r="2" fill="#ffffff"/>
        <circle cx="23" cy="22" r="1.2" fill="#ca8a04"/>
        <line x1="18" y1="8" x2="30" y2="8" stroke="#ca8a04" strokeWidth="2.5" strokeLinecap="round"/>
      </svg>
    );
  }

  // 5. SQL Foundations (Database cylinder stack)
  if (s.includes('sql') || l === 'sql') {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <ellipse cx="24" cy="13" rx="16" ry="6" fill="#a78bfa" stroke="#7c3aed" strokeWidth="2"/>
        <path d="M8 13V23C8 26.3 15.2 29 24 29C32.8 29 40 26.3 40 23V13" fill="#7c3aed" stroke="#7c3aed" strokeWidth="2"/>
        <ellipse cx="24" cy="23" rx="16" ry="6" fill="#c4b5fd" stroke="#7c3aed" strokeWidth="1.5"/>
        <path d="M8 23V33C8 36.3 15.2 39 24 39C32.8 39 40 36.3 40 33V23" fill="#7c3aed" stroke="#5b21b6" strokeWidth="2"/>
        <rect x="15" y="27" width="18" height="10" rx="3" fill="#0f172a"/>
        <text x="24" y="34.5" fill="#38bdf8" fontSize="6.5" fontWeight="900" textAnchor="middle" fontFamily="sans-serif">SQL</text>
      </svg>
    );
  }

  // 6. Java Essentials (Steaming coffee cup)
  if (s.includes('java') || l === 'java') {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <path d="M12 20H32V32C32 36.4 28.4 40 24 40C19.6 40 16 36.4 16 32V20" fill="#0284c7" stroke="#0369a1" strokeWidth="2"/>
        <path d="M32 23H35C37.2 23 39 24.8 39 27C39 29.2 37.2 31 35 31H32" stroke="#0369a1" strokeWidth="2.5" strokeLinecap="round"/>
        <ellipse cx="22" cy="20" rx="10" ry="2.5" fill="#38bdf8" stroke="#0284c7" strokeWidth="1.5"/>
        <path d="M19 15C19 12 21 11 21 8" stroke="#dc2626" strokeWidth="2" strokeLinecap="round"/>
        <path d="M25 16C25 13 27 12 27 9" stroke="#ea580c" strokeWidth="2" strokeLinecap="round"/>
        <ellipse cx="22" cy="42" rx="13" ry="2" fill="#cbd5e1"/>
      </svg>
    );
  }

  // 7. Web Development (HTML5 & CSS3 & JS badges)
  if (s.includes('web') || l === 'javascript' || s.includes('html')) {
    return (
      <svg width={size} height={size} viewBox="0 0 54 44" fill="none">
        {/* HTML Shield */}
        <path d="M6 6L9 36L21 39.5L33 36L36 6H6Z" fill="#ea580c"/>
        <path d="M21 9V36.5L30.5 33.8L33 9H21Z" fill="#f97316"/>
        <text x="21" y="27" fill="#ffffff" fontSize="16" fontWeight="900" textAnchor="middle" fontFamily="sans-serif">5</text>
        {/* JS Badge overlap */}
        <rect x="25" y="16" width="22" height="22" rx="4" fill="#facc15" stroke="#ca8a04" strokeWidth="1.5"/>
        <text x="36" y="32" fill="#0f172a" fontSize="11" fontWeight="800" textAnchor="middle" fontFamily="sans-serif">JS</text>
      </svg>
    );
  }

  // 8. Problem Solving & DSA (Mountain peak with summit flag)
  if (s.includes('problem-solving') || s.includes('dsa') || s.includes('competitive')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <polygon points="24,10 6,40 42,40" fill="#a78bfa" stroke="#7c3aed" strokeWidth="2"/>
        <polygon points="24,10 18,20 23,24 27,21 30,23 24,10" fill="#ffffff"/>
        <polygon points="34,22 24,40 44,40" fill="#6d28d9"/>
        <line x1="24" y1="10" x2="24" y2="4" stroke="#b91c1c" strokeWidth="2" strokeLinecap="round"/>
        <polygon points="24,4 32,7 24,10" fill="#ef4444"/>
      </svg>
    );
  }

  // 9. C++ Essentials
  if (s.includes('cpp') || l === 'cpp') {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <polygon points="24,6 40,15 40,33 24,42 8,33 8,15" fill="#0284c7" stroke="#0369a1" strokeWidth="2"/>
        <text x="20" y="28" fill="#ffffff" fontSize="15" fontWeight="900" textAnchor="middle" fontFamily="sans-serif">C</text>
        <text x="31" y="23" fill="#38bdf8" fontSize="10" fontWeight="900" textAnchor="middle" fontFamily="sans-serif">++</text>
      </svg>
    );
  }

  // 10. AI & Machine Learning
  if (s.includes('intelligence') || s.includes('machine-learning') || s.includes('ai')) {
    return (
      <svg width={size} height={size} viewBox="0 0 48 48" fill="none">
        <circle cx="24" cy="24" r="7" fill="#7c3aed"/>
        <circle cx="12" cy="14" r="4" fill="#38bdf8"/>
        <circle cx="36" cy="14" r="4" fill="#ec4899"/>
        <circle cx="12" cy="34" r="4" fill="#34d399"/>
        <circle cx="36" cy="34" r="4" fill="#f59e0b"/>
        <line x1="24" y1="24" x2="12" y2="14" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="36" y2="14" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="12" y2="34" stroke="#7c3aed" strokeWidth="2"/>
        <line x1="24" y1="24" x2="36" y2="34" stroke="#7c3aed" strokeWidth="2"/>
      </svg>
    );
  }

  // Fallback: Terminal Code
  return (
    <div style={{ width: size, height: size, borderRadius: 10, background: '#ede9fe', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#7c3aed' }}>
      <Code2 size={Math.round(size * 0.56)} strokeWidth={2.2} />
    </div>
  );
}

