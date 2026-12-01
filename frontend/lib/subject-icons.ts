export type SubjectIconCategory =
  | 'Core CS'
  | 'Systems & Networks'
  | 'AI & Data'
  | 'Development & Cloud'
  | 'Engineering'
  | 'Applied Sciences'
  | 'Design & Business'
  | 'Custom';

export interface SubjectIconDef {
  id: string;
  name: string;
  category: SubjectIconCategory;
  src: string;
  gradient: string;
  tags: string[];
  isCustom?: boolean;
}

export function isCustomSubjectIcon(value?: string | null): boolean {
  if (!value) return false;
  const trimmed = value.trim();
  return (
    trimmed.startsWith('/api/uploads/') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('http://')
  );
}

export const SUBJECT_ICONS: SubjectIconDef[] = [
  // ── Core CS ──────────────────────────────────────────────────────────────
  {
    id: 'datastruct',
    name: 'Data Structures & Algorithms',
    category: 'Core CS',
    src: '/subjects/datastruct.jpg',
    gradient: 'linear-gradient(135deg, #6366f1, #7c3aed)',
    tags: ['dsa', 'data structures', 'arrays', 'trees', 'graphs', 'cs3401', 'cs201'],
  },
  {
    id: 'oop',
    name: 'Object Oriented Programming',
    category: 'Core CS',
    src: '/subjects/oop.jpg',
    gradient: 'linear-gradient(135deg, #f97316, #ea580c)',
    tags: ['java', 'c++', 'oop', 'cs3391', 'classes', 'programming'],
  },
  {
    id: 'math_algo',
    name: 'Discrete Math & Logic',
    category: 'Core CS',
    src: '/subjects/math_algo.jpg',
    gradient: 'linear-gradient(135deg, #ec4899, #8b5cf6)',
    tags: ['math', 'discrete', 'logic', 'algorithms', 'combinatorics', 'proofs'],
  },
  {
    id: 'compilers',
    name: 'Compilers & Automata',
    category: 'Core CS',
    src: '/subjects/compilers.jpg',
    gradient: 'linear-gradient(135deg, #9333ea, #f59e0b)',
    tags: ['compiler', 'automata', 'toc', 'theory', 'parsing', 'ast', 'lexer'],
  },

  // ── Systems & Networks ───────────────────────────────────────────────────
  {
    id: 'os',
    name: 'Operating Systems & Kernels',
    category: 'Systems & Networks',
    src: '/subjects/os.jpg',
    gradient: 'linear-gradient(135deg, #a855f7, #7c3aed)',
    tags: ['os', 'kernel', 'processes', 'memory', 'linux', 'cs3451'],
  },
  {
    id: 'networks',
    name: 'Computer Networks & Web',
    category: 'Systems & Networks',
    src: '/subjects/networks.jpg',
    gradient: 'linear-gradient(135deg, #10b981, #059669)',
    tags: ['networking', 'tcp', 'ip', 'lan', 'routing', 'cs3361', 'cs304'],
  },
  {
    id: 'cybersecurity',
    name: 'Cybersecurity & Cryptography',
    category: 'Systems & Networks',
    src: '/subjects/cybersecurity.jpg',
    gradient: 'linear-gradient(135deg, #06b6d4, #7c3aed)',
    tags: ['cyber', 'security', 'cryptography', 'infosec', 'hacking', 'firewall', 'iam'],
  },

  // ── AI & Data ────────────────────────────────────────────────────────────
  {
    id: 'database',
    name: 'Database Systems & SQL',
    category: 'AI & Data',
    src: '/subjects/database.jpg',
    gradient: 'linear-gradient(135deg, #0ea5e9, #0284c7)',
    tags: ['dbms', 'sql', 'rdbms', 'nosql', 'postgres', 'cs3492', 'db-104'],
  },
  {
    id: 'ai_ml',
    name: 'Artificial Intelligence & ML',
    category: 'AI & Data',
    src: '/subjects/ai_ml.jpg',
    gradient: 'linear-gradient(135deg, #8b5cf6, #3b82f6)',
    tags: ['ai', 'ml', 'machine learning', 'deep learning', 'neural', 'llm'],
  },
  {
    id: 'data_science',
    name: 'Data Science & Analytics',
    category: 'AI & Data',
    src: '/subjects/data_science.jpg',
    gradient: 'linear-gradient(135deg, #10b981, #8b5cf6)',
    tags: ['data science', 'analytics', 'bi', 'visualization', 'pandas', 'big data'],
  },
  {
    id: 'computer_vision',
    name: 'Computer Vision & Graphics',
    category: 'AI & Data',
    src: '/subjects/computer_vision.jpg',
    gradient: 'linear-gradient(135deg, #0ea5e9, #1e293b)',
    tags: ['vision', 'opencv', 'graphics', 'image processing', '3d', 'rendering'],
  },

  // ── Development & Cloud ──────────────────────────────────────────────────
  {
    id: 'cloud_cyber',
    name: 'Cloud Computing & Infra',
    category: 'Development & Cloud',
    src: '/subjects/cloud_cyber.jpg',
    gradient: 'linear-gradient(135deg, #06b6d4, #0284c7)',
    tags: ['cloud', 'aws', 'gcp', 'azure', 'kubernetes', 'docker', 'distributed'],
  },
  {
    id: 'web_mobile',
    name: 'Web & Mobile App Dev',
    category: 'Development & Cloud',
    src: '/subjects/web_mobile.jpg',
    gradient: 'linear-gradient(135deg, #3b82f6, #1d4ed8)',
    tags: ['web', 'frontend', 'react', 'mobile', 'android', 'ios', 'cs102', 'cs3111'],
  },
  {
    id: 'software_eng',
    name: 'Software Engineering & DevOps',
    category: 'Development & Cloud',
    src: '/subjects/software_eng.jpg',
    gradient: 'linear-gradient(135deg, #10b981, #0ea5e9)',
    tags: ['devops', 'se', 'testing', 'ci/cd', 'agile', 'git', 'pipeline'],
  },
  {
    id: 'blockchain',
    name: 'Blockchain & Distributed Ledger',
    category: 'Development & Cloud',
    src: '/subjects/blockchain.jpg',
    gradient: 'linear-gradient(135deg, #8b5cf6, #14b8a6)',
    tags: ['blockchain', 'web3', 'solidity', 'smart contracts', 'consensus', 'ledger'],
  },

  // ── Engineering ──────────────────────────────────────────────────────────
  {
    id: 'robotics_iot',
    name: 'Robotics & Embedded IoT',
    category: 'Engineering',
    src: '/subjects/robotics_iot.jpg',
    gradient: 'linear-gradient(135deg, #f59e0b, #d97706)',
    tags: ['iot', 'robotics', 'arduino', 'sensors', 'embedded', 'mechatronics'],
  },
  {
    id: 'electronics_vlsi',
    name: 'Electronics, VLSI & Circuits',
    category: 'Engineering',
    src: '/subjects/electronics_vlsi.jpg',
    gradient: 'linear-gradient(135deg, #10b981, #eab308)',
    tags: ['vlsi', 'electronics', 'ece', 'eee', 'microprocessor', 'verilog', 'circuits', 'pcb'],
  },
  {
    id: 'mechanical_cad',
    name: 'Mechanical Engineering & CAD',
    category: 'Engineering',
    src: '/subjects/mechanical_cad.jpg',
    gradient: 'linear-gradient(135deg, #64748b, #f97316)',
    tags: ['mechanical', 'cad', 'thermodynamics', 'fluid', 'manufacturing', 'turbine', 'gears'],
  },
  {
    id: 'civil_arch',
    name: 'Civil & Structural Engineering',
    category: 'Engineering',
    src: '/subjects/civil_arch.jpg',
    gradient: 'linear-gradient(135deg, #0284c7, #64748b)',
    tags: ['civil', 'architecture', 'structural', 'surveying', 'bridge', 'construction'],
  },

  // ── Applied Sciences ─────────────────────────────────────────────────────
  {
    id: 'science_physics',
    name: 'Physics & Quantum Science',
    category: 'Applied Sciences',
    src: '/subjects/science_physics.jpg',
    gradient: 'linear-gradient(135deg, #ec4899, #06b6d4)',
    tags: ['physics', 'science', 'quantum', 'optics', 'electromagnetism'],
  },
  {
    id: 'chemistry_bio',
    name: 'Chemistry & Biotechnology',
    category: 'Applied Sciences',
    src: '/subjects/chemistry_bio.jpg',
    gradient: 'linear-gradient(135deg, #10b981, #a855f7)',
    tags: ['chemistry', 'biology', 'biotech', 'genetics', 'dna', 'organic', 'lab'],
  },
  {
    id: 'calculus_stats',
    name: 'Calculus & Probability Stats',
    category: 'Applied Sciences',
    src: '/subjects/calculus_stats.jpg',
    gradient: 'linear-gradient(135deg, #d946ef, #3b82f6)',
    tags: ['calculus', 'linear algebra', 'statistics', 'probability', 'differential', 'matrices'],
  },

  // ── Design & Business ────────────────────────────────────────────────────
  {
    id: 'ui_ux_design',
    name: 'UI/UX & Product Design',
    category: 'Design & Business',
    src: '/subjects/ui_ux_design.jpg',
    gradient: 'linear-gradient(135deg, #f43f5e, #fb923c)',
    tags: ['ui', 'ux', 'design', 'figma', 'hci', 'prototyping', 'interaction'],
  },
  {
    id: 'business_mgmt',
    name: 'Business, Finance & Mgmt',
    category: 'Design & Business',
    src: '/subjects/business_mgmt.jpg',
    gradient: 'linear-gradient(135deg, #2563eb, #ca8a04)',
    tags: ['business', 'management', 'finance', 'economics', 'marketing', 'accounting', 'bdm'],
  },
];

const CODE_TO_ICON_ID: Record<string, string> = {
  CS3401: 'datastruct',
  CS3492: 'database',
  CS3391: 'oop',
  CS3451: 'os',
  CS3361: 'networks',
  CS3111: 'web_mobile',
  CS102: 'web_mobile',
  CS201: 'datastruct',
  CS304: 'networks',
};

export function getSubjectIconDef(iconKey?: string, code?: string, name?: string, index = 0): SubjectIconDef {
  // 0. Custom uploaded icon URL
  if (isCustomSubjectIcon(iconKey)) {
    const cleanUrl = iconKey!.trim();
    return {
      id: cleanUrl,
      name: 'Custom Uploaded Icon',
      category: 'Custom',
      src: cleanUrl,
      gradient: 'linear-gradient(135deg, #7c3aed, #7c3aed)',
      tags: ['custom', 'uploaded'],
      isCustom: true,
    };
  }

  // 1. Exact match on iconKey
  if (iconKey) {
    const found = SUBJECT_ICONS.find(i => i.id === iconKey.toLowerCase().trim());
    if (found) return found;
  }

  // 2. Code match
  const cleanCode = (code || '').toUpperCase().trim();
  if (cleanCode && CODE_TO_ICON_ID[cleanCode]) {
    const found = SUBJECT_ICONS.find(i => i.id === CODE_TO_ICON_ID[cleanCode]);
    if (found) return found;
  }

  // 3. Name fuzzy match
  const cleanName = (name || '').toLowerCase();
  if (cleanName) {
    if (cleanName.includes('data struct') || cleanName.includes('dsa')) {
      return SUBJECT_ICONS.find(i => i.id === 'datastruct')!;
    }
    if (cleanName.includes('cyber') || cleanName.includes('cryptograph') || cleanName.includes('infosec')) {
      return SUBJECT_ICONS.find(i => i.id === 'cybersecurity')!;
    }
    if (cleanName.includes('compiler') || cleanName.includes('automata') || cleanName.includes('computation')) {
      return SUBJECT_ICONS.find(i => i.id === 'compilers')!;
    }
    if (cleanName.includes('data science') || cleanName.includes('analytics') || cleanName.includes('big data')) {
      return SUBJECT_ICONS.find(i => i.id === 'data_science')!;
    }
    if (cleanName.includes('vision') || cleanName.includes('graphic') || cleanName.includes('image proc')) {
      return SUBJECT_ICONS.find(i => i.id === 'computer_vision')!;
    }
    if (cleanName.includes('blockchain') || cleanName.includes('web3') || cleanName.includes('ledger')) {
      return SUBJECT_ICONS.find(i => i.id === 'blockchain')!;
    }
    if (cleanName.includes('vlsi') || cleanName.includes('electronic') || cleanName.includes('circuit') || cleanName.includes('microproc')) {
      return SUBJECT_ICONS.find(i => i.id === 'electronics_vlsi')!;
    }
    if (cleanName.includes('mechanic') || cleanName.includes('thermo') || cleanName.includes('cad')) {
      return SUBJECT_ICONS.find(i => i.id === 'mechanical_cad')!;
    }
    if (cleanName.includes('civil') || cleanName.includes('structur') || cleanName.includes('architect')) {
      return SUBJECT_ICONS.find(i => i.id === 'civil_arch')!;
    }
    if (cleanName.includes('chem') || cleanName.includes('bio') || cleanName.includes('genetic')) {
      return SUBJECT_ICONS.find(i => i.id === 'chemistry_bio')!;
    }
    if (cleanName.includes('calcul') || cleanName.includes('statist') || cleanName.includes('probab') || cleanName.includes('linear algebra')) {
      return SUBJECT_ICONS.find(i => i.id === 'calculus_stats')!;
    }
    if (cleanName.includes('ui/ux') || cleanName.includes('ux') || cleanName.includes('design') || cleanName.includes('hci')) {
      return SUBJECT_ICONS.find(i => i.id === 'ui_ux_design')!;
    }
    if (cleanName.includes('business') || cleanName.includes('financ') || cleanName.includes('manag') || cleanName.includes('econ')) {
      return SUBJECT_ICONS.find(i => i.id === 'business_mgmt')!;
    }
    if (cleanName.includes('data') || cleanName.includes('sql') || cleanName.includes('db')) {
      return SUBJECT_ICONS.find(i => i.id === 'database')!;
    }
    if (cleanName.includes('object') || cleanName.includes('oop') || cleanName.includes('java')) {
      return SUBJECT_ICONS.find(i => i.id === 'oop')!;
    }
    if (cleanName.includes('operat') || cleanName.includes('kernel') || cleanName.includes('system')) {
      return SUBJECT_ICONS.find(i => i.id === 'os')!;
    }
    if (cleanName.includes('network') || cleanName.includes('web tech')) {
      return SUBJECT_ICONS.find(i => i.id === 'networks')!;
    }
    if (cleanName.includes('ai') || cleanName.includes('intelligence') || cleanName.includes('machine learning')) {
      return SUBJECT_ICONS.find(i => i.id === 'ai_ml')!;
    }
    if (cleanName.includes('cloud') || cleanName.includes('security')) {
      return SUBJECT_ICONS.find(i => i.id === 'cloud_cyber')!;
    }
    if (cleanName.includes('python') || cleanName.includes('web') || cleanName.includes('mobile')) {
      return SUBJECT_ICONS.find(i => i.id === 'web_mobile')!;
    }
    if (cleanName.includes('robot') || cleanName.includes('iot') || cleanName.includes('embedded')) {
      return SUBJECT_ICONS.find(i => i.id === 'robotics_iot')!;
    }
    if (cleanName.includes('math') || cleanName.includes('algo')) {
      return SUBJECT_ICONS.find(i => i.id === 'math_algo')!;
    }
    if (cleanName.includes('physic') || cleanName.includes('science')) {
      return SUBJECT_ICONS.find(i => i.id === 'science_physics')!;
    }
    if (cleanName.includes('software') || cleanName.includes('devops')) {
      return SUBJECT_ICONS.find(i => i.id === 'software_eng')!;
    }
  }

  // 4. Default fallback by cyclic index
  return SUBJECT_ICONS[index % SUBJECT_ICONS.length];
}
