import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { apiCall, type Session } from './api';

interface AuthValue {
  session: Session | null;
  signIn: (persona: { label: string; subject: string; tenant_id: string; role: Session['role'] }) => Promise<void>;
  signOut: () => void;
}

const KEY = 'adaptive-learning-session';
const AuthContext = createContext<AuthValue | null>(null);

function load(): Session | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(load);
  const value = useMemo<AuthValue>(
    () => ({
      session,
      signIn: async (p) => {
        const res = await apiCall<{ access_token: string }>('/v1/auth/dev-token', {
          method: 'POST',
          body: { subject: p.subject, tenant_id: p.tenant_id, role: p.role },
        });
        const next: Session = { token: res.access_token, subject: p.subject, role: p.role,
          tenant_id: p.tenant_id, label: p.label };
        sessionStorage.setItem(KEY, JSON.stringify(next));
        setSession(next);
      },
      signOut: () => {
        sessionStorage.removeItem(KEY);
        setSession(null);
      },
    }),
    [session],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext);
  if (!v) throw new Error('useAuth outside AuthProvider');
  return v;
}
