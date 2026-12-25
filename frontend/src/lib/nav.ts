/**
 * Single source of truth for the left menu. Contract (brief section 4):
 *  - domain menus first;
 *  - then the Knowledge Base section, in this exact order:
 *    Term glossary, About this Project, Tools & Frameworks, Explain the Code, API Reference;
 *  - "Check My Understanding" is the LAST item in the whole left menu.
 */
export interface NavItem {
  key: string;
  label: string;
  path: string;
  roles?: Array<'learner' | 'instructor' | 'admin' | 'analyst'>;
  icon: string;
}

export const DOMAIN_MENU: NavItem[] = [
  { key: 'dashboard', label: 'Dashboard', path: '/', icon: 'M3 12l9-9 9 9M5 10v10h14V10' },
  { key: 'learners', label: 'Learners & Attempts', path: '/learners', icon: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0' },
  { key: 'workflow', label: 'Workflow Runs', path: '/workflow', icon: 'M4 6h6v6H4zM14 6h6v6h-6zM9 15h6v3H9z' },
  { key: 'approvals', label: 'Approvals', path: '/approvals', icon: 'M5 12l4 4 10-10' },
  { key: 'ingestion', label: 'Ingestion & Search', path: '/ingestion', icon: 'M4 4h16v4H4zM4 12h16v8H4z' },
  { key: 'audit', label: 'Audit', path: '/audit', icon: 'M6 3h9l3 3v15H6zM9 10h6M9 14h6' },
];

export const KB_MENU: NavItem[] = [
  { key: 'glossary', label: 'Term glossary', path: '/kb/glossary', icon: 'M4 5h10v14H4zM14 5h6v14h-6' },
  { key: 'about', label: 'About this Project', path: '/kb/about', icon: 'M12 8h.01M11 12h1v5h1' },
  { key: 'tools', label: 'Tools & Frameworks', path: '/kb/tools', icon: 'M14 6l4 4-8 8H6v-4zM4 20h16' },
  { key: 'explain', label: 'Explain the Code', path: '/kb/code', icon: 'M8 7l-5 5 5 5M16 7l5 5-5 5' },
  { key: 'api', label: 'API Reference', path: '/kb/api', icon: 'M4 6h16M4 12h16M4 18h10' },
];

export const CHECK_ITEM: NavItem = {
  key: 'check',
  label: 'Check My Understanding',
  path: '/kb/check',
  icon: 'M9 12l2 2 4-4M12 3a9 9 0 110 18 9 9 0 010-18z',
};

export const FULL_MENU_ORDER: string[] = [
  ...DOMAIN_MENU.map((i) => i.label),
  ...KB_MENU.map((i) => i.label),
  CHECK_ITEM.label,
];
