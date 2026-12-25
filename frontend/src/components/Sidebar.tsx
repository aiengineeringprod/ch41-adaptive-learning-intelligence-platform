import { NavLink } from 'react-router-dom';
import { CHECK_ITEM, DOMAIN_MENU, KB_MENU } from '../lib/nav';

function Item({ to, label, icon, end }: { to: string; label: string; icon: string; end?: boolean }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
      <svg viewBox="0 0 24 24" aria-hidden="true" className="nav-icon">
        <path d={icon} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span>{label}</span>
    </NavLink>
  );
}

export function Sidebar() {
  return (
    <nav className="sidebar" aria-label="Main menu">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">AL</span>
        <div>
          <div className="brand-title">Adaptive Learning</div>
          <div className="brand-sub">Intelligence Platform</div>
        </div>
      </div>
      <div className="nav-section" data-testid="domain-menu">
        <div className="nav-heading">Workspace</div>
        {DOMAIN_MENU.map((i) => (
          <Item key={i.key} to={i.path} label={i.label} icon={i.icon} end={i.path === '/'} />
        ))}
      </div>
      <div className="nav-section" data-testid="kb-menu">
        <div className="nav-heading">Knowledge Base</div>
        {KB_MENU.map((i) => (
          <Item key={i.key} to={i.path} label={i.label} icon={i.icon} />
        ))}
        <Item to={CHECK_ITEM.path} label={CHECK_ITEM.label} icon={CHECK_ITEM.icon} />
      </div>
    </nav>
  );
}
