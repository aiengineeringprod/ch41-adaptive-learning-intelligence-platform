import { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiCall } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { AnimatedCounter } from '../components/AnimatedCounter';
import { ArchitectureInfographic } from '../components/Infographic';
import { ErrorBanner } from '../components/ErrorBanner';

interface Persona { label: string; subject: string; role: string }
interface Mastery { items: Array<{ skill_code: string; p_mastery: number; uncertainty: number; evidence_count: number; interval_low: number; interval_high: number }> }

export function Dashboard() {
  const { session } = useAuth();
  const skills = useApi<{ total: number }>('/v1/curriculum/skills?limit=1');
  const approvals = useApi<{ total: number; items: Array<{ status: string }> }>(
    session?.role === 'learner' ? null : '/v1/approvals?limit=50');
  const [learners, setLearners] = useState<Persona[]>([]);
  const [learnerId, setLearnerId] = useState<string>('');
  const [mastery, setMastery] = useState<Mastery | null>(null);
  const [err, setErr] = useState<unknown>(null);

  useEffect(() => {
    if (!session) return;
    apiCall<Persona[]>('/v1/demo/personas').then((all) => {
      const ls = all.filter((p) => p.role === 'learner');
      setLearners(ls);
      const own = session.role === 'learner' ? session.subject : ls[0]?.subject;
      if (own) setLearnerId(own);
    }).catch(setErr);
  }, [session]);

  useEffect(() => {
    if (!session || !learnerId) return;
    apiCall<Mastery>(`/v1/learners/${learnerId}/mastery`, { token: session.token }).then(setMastery).catch(setErr);
  }, [session, learnerId]);

  const pending = approvals.data?.items.filter((a) => a.status === 'proposed' || a.status === 'approved').length ?? 0;
  const chart = (mastery?.items ?? []).map((m) => ({
    skill: m.skill_code,
    mastery: Math.round(m.p_mastery * 100),
    uncertainty: Math.round(m.uncertainty * 100),
  }));

  return (
    <section className="page">
      <header className="page-head">
        <h1>Dashboard</h1>
        <p className="muted">Evidence, mastery with uncertainty, and advisory next steps for one institution.</p>
      </header>
      <ErrorBanner error={err ?? skills.error ?? approvals.error} />
      <div className="stat-row">
        <div className="stat"><span className="stat-label">Skills in graph</span><span className="stat-value"><AnimatedCounter value={skills.data?.total ?? 0} /></span></div>
        <div className="stat"><span className="stat-label">Learners in demo</span><span className="stat-value"><AnimatedCounter value={learners.length} /></span></div>
        <div className="stat"><span className="stat-label">Open approvals</span><span className="stat-value"><AnimatedCounter value={pending} /></span></div>
        <div className="stat"><span className="stat-label">Mean mastery</span><span className="stat-value"><AnimatedCounter value={mastery && mastery.items.length ? mastery.items.reduce((a, m) => a + m.p_mastery, 0) / mastery.items.length * 100 : 0} decimals={0} suffix="%" /></span></div>
      </div>
      <div className="card">
        <div className="card-head">
          <h2>Mastery by skill</h2>
          {session?.role !== 'learner' && (
            <select aria-label="Learner" value={learnerId} onChange={(e) => setLearnerId(e.target.value)}>
              {learners.map((l) => <option key={l.subject} value={l.subject}>{l.label}</option>)}
            </select>
          )}
        </div>
        <div className="chart-box">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="skill" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} unit="%" />
              <Tooltip formatter={(v: number) => `${v}%`} />
              <Bar dataKey="mastery" name="Mastery" fill="#4f46e5" radius={[6, 6, 0, 0]} isAnimationActive />
              <Bar dataKey="uncertainty" name="Uncertainty" fill="#f59e0b" radius={[6, 6, 0, 0]} isAnimationActive />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="card">
        <h2>How the platform works</h2>
        <ArchitectureInfographic />
      </div>
    </section>
  );
}
