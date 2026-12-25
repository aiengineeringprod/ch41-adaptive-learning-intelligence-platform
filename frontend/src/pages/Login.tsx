import { useEffect, useState } from 'react';
import { apiCall, type Session } from '../lib/api';
import { useAuth } from '../lib/auth';
import { ErrorBanner } from '../components/ErrorBanner';

interface Persona { label: string; subject: string; tenant_id: string; role: Session['role'] }

export function Login() {
  const { signIn } = useAuth();
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    apiCall<Persona[]>('/v1/demo/personas').then(setPersonas).catch(setError);
  }, []);
  return (
    <div className="login">
      <div className="login-card">
        <h1>Adaptive Learning Intelligence Platform</h1>
        <p className="muted">Demo sign-in with synthetic personas. Dev tokens are refused when APP_ENV=production.</p>
        <ErrorBanner error={error} />
        <div className="persona-grid">
          {personas.map((p) => (
            <button key={p.subject} type="button" className="persona" onClick={() => signIn(p).catch(setError)}>
              <span className={`role-chip role-${p.role}`}>{p.role}</span>
              <span>{p.label}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
