import { Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { Sidebar } from './Sidebar';

export function Layout() {
  const { session, signOut } = useAuth();
  const location = useLocation();
  return (
    <div className="shell">
      <Sidebar />
      <div className="main">
        <header className="topbar">
          <div className="crumb">Institution <strong>{session?.tenant_id}</strong></div>
          <div className="who">
            <span className={`role-chip role-${session?.role}`}>{session?.role}</span>
            <span className="who-label">{session?.label}</span>
            <button type="button" className="btn ghost" onClick={signOut}>Sign out</button>
          </div>
        </header>
        <main className="content" key={location.pathname} data-testid="page">
          <Outlet />
        </main>
        <footer className="footer">Synthetic demo data only. Advisory recommendations; no automatic grading.</footer>
      </div>
    </div>
  );
}
