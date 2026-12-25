import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Sidebar } from '../src/components/Sidebar';
import { FULL_MENU_ORDER, KB_MENU, CHECK_ITEM } from '../src/lib/nav';

function renderSidebar() {
  return render(<MemoryRouter><Sidebar /></MemoryRouter>);
}

describe('left menu contract', () => {
  it('lists the Knowledge Base sub-menu in the mandated order', () => {
    renderSidebar();
    const kb = within(screen.getByTestId('kb-menu'));
    const labels = kb.getAllByRole('link').map((a) => a.textContent);
    expect(labels).toEqual([
      'Term glossary',
      'About this Project',
      'Tools & Frameworks',
      'Explain the Code',
      'API Reference',
      'Check My Understanding',
    ]);
  });

  it('puts Check My Understanding as the very last item of the whole left menu', () => {
    renderSidebar();
    const all = screen.getByRole('navigation', { name: 'Main menu' }).querySelectorAll('a');
    const last = all[all.length - 1];
    expect(last.textContent).toBe(CHECK_ITEM.label);
    expect(FULL_MENU_ORDER[FULL_MENU_ORDER.length - 1]).toBe('Check My Understanding');
  });

  it('shows domain menus before the Knowledge Base section', () => {
    renderSidebar();
    const domain = within(screen.getByTestId('domain-menu')).getAllByRole('link').map((a) => a.textContent);
    expect(domain).toEqual(['Dashboard', 'Learners & Attempts', 'Workflow Runs', 'Approvals', 'Ingestion & Search', 'Audit']);
    const order = FULL_MENU_ORDER;
    expect(order.indexOf('Audit')).toBeLessThan(order.indexOf('Term glossary'));
  });

  it('exposes exactly the five Knowledge Base pages plus the check item', () => {
    expect(KB_MENU.map((i) => i.key)).toEqual(['glossary', 'about', 'tools', 'explain', 'api']);
  });
});
