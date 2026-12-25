import { useEffect, useState } from 'react';
import { apiCall, newIdempotencyKey, type Session } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { StateBadge } from '../components/StateBadge';
import { WorkflowSteps, type StepView } from '../components/WorkflowSteps';
import { ErrorBanner } from '../components/ErrorBanner';

interface Rec {
  id: string; skill_code: string; intervention_kind: string; target_item_code: string | null; rationale: string;
  confidence: number; uncertainty: number; evidence_refs: { attempt_ids?: string[]; evidence_count?: number };
  provenance: { fairness_verdict?: string; coach_hint?: string | null }; human_review_required: boolean; status: string;
}
interface Run { id: string; status: string; steps: StepView[]; recommendations: Rec[]; error: string | null; next_node: string | null; created_at: string; learner_id: string }
interface Persona { label: string; subject: string; role: string }
interface Approval { id: string; status: string }

export function WorkflowRuns() {
  const { session } = useAuth();
  const [learners, setLearners] = useState<Persona[]>([]);
  const [learnerId, setLearnerId] = useState('');
  const [current, setCurrent] = useState<Run | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [pauseAfter, setPauseAfter] = useState('');
  const [overrideFor, setOverrideFor] = useState<string | null>(null);
  const [overrideKind, setOverrideKind] = useState('explanation');
  const [reason, setReason] = useState('Learner needs a worked example first.');
  const [lastApproval, setLastApproval] = useState<Approval | null>(null);
  const runs = useApi<{ items: Run[]; total: number }>('/v1/workflow-runs?limit=10', [current?.id]);

  useEffect(() => {
    if (!session) return;
    apiCall<Persona[]>('/v1/demo/personas').then((all) => {
      const ls = all.filter((p) => p.role === 'learner');
      setLearners(ls);
      setLearnerId(session.role === 'learner' ? session.subject : ls[0]?.subject ?? '');
    }).catch(setError);
  }, [session]);

  async function run() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const out = await apiCall<Run>('/v1/interventions/recommend', {
        method: 'POST', token: session.token, headers: { 'Idempotency-Key': newIdempotencyKey() },
        body: { learner_id: learnerId, ...(pauseAfter ? { pause_after_node: pauseAfter } : {}) },
      });
      setCurrent(out);
      runs.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function control(action: 'resume' | 'pause' | 'cancel') {
    if (!session || !current) return;
    try {
      setCurrent(await apiCall<Run>(`/v1/workflow-runs/${current.id}/${action}`, { method: 'POST', token: session.token }));
      runs.reload();
    } catch (e) {
      setError(e);
    }
  }

  async function feedback(recId: string, kind: string) {
    if (!session) return;
    try {
      await apiCall(`/v1/recommendations/${recId}/feedback`, { method: 'POST', token: session.token, body: { kind, comment: '' } });
    } catch (e) {
      setError(e);
    }
  }

  async function proposeOverride(recId: string) {
    if (!session) return;
    try {
      const a = await apiCall<Approval>(`/v1/recommendations/${recId}/override`, {
        method: 'POST', token: session.token, body: { intervention_kind: overrideKind, reason },
      });
      setLastApproval(a);
      setOverrideFor(null);
    } catch (e) {
      setError(e);
    }
  }

  const canOverride = session?.role === 'instructor';
  return (
    <section className="page">
      <header className="page-head">
        <h1>Workflow Runs</h1>
        <p className="muted">LangGraph run: each agent writes a checkpoint. Recommendations are proposed, never auto-applied.</p>
      </header>
      <ErrorBanner error={error} />
      <div className="card toolbar">
        <label>Learner
          <select value={learnerId} onChange={(e) => setLearnerId(e.target.value)} disabled={session?.role === 'learner'}>
            {learners.map((l) => <option key={l.subject} value={l.subject}>{l.label}</option>)}
          </select>
        </label>
        <label>Pause after (demo)
          <select value={pauseAfter} onChange={(e) => setPauseAfter(e.target.value)}>
            <option value="">Run to completion</option>
            {['content_mapping', 'intervention_planner', 'assessment_coach'].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <button className="btn primary" type="button" onClick={run} disabled={busy || !learnerId}>
          {busy ? 'Running...' : 'Run primary workflow'}
        </button>
      </div>

      {current && (
        <div className="card" data-testid="run-card">
          <div className="card-head">
            <h2>Run {current.id.slice(0, 8)}</h2>
            <StateBadge state={current.status} />
          </div>
          {current.error && <p className="banner error">{current.error}</p>}
          <WorkflowSteps steps={current.steps} status={current.status} />
          <div className="row gap">
            {current.status === 'paused' && <button className="btn" onClick={() => control('resume')}>Resume from checkpoint</button>}
            {(current.status === 'failed' || current.status === 'timed_out') && <button className="btn" onClick={() => control('resume')}>Retry from checkpoint</button>}
            {current.status === 'running' && <button className="btn" onClick={() => control('pause')}>Pause</button>}
            {(current.status === 'running' || current.status === 'paused') && <button className="btn danger" onClick={() => control('cancel')}>Cancel</button>}
          </div>
          <h3>Proposed interventions</h3>
          {current.recommendations.length === 0 && <p className="muted">No recommendations for this run yet.</p>}
          <ul className="rec-list">
            {current.recommendations.map((r) => (
              <li key={r.id} className="rec" data-testid="recommendation">
                <div className="card-head">
                  <div><strong>{r.skill_code}</strong> <span className={`kind kind-${r.intervention_kind}`}>{r.intervention_kind}</span>
                    {r.target_item_code && <span className="muted"> item {r.target_item_code}</span>}</div>
                  <StateBadge state={r.status} />
                </div>
                <p>{r.rationale}</p>
                <div className="conf">
                  <span>Confidence {Math.round(r.confidence * 100)}%</span>
                  <div className="conf-bar"><div style={{ width: `${Math.round(r.confidence * 100)}%` }} /></div>
                  <span className="muted">uncertainty {r.uncertainty.toFixed(2)} | evidence {r.evidence_refs.evidence_count ?? 0} | attempts {(r.evidence_refs.attempt_ids ?? []).length}</span>
                </div>
                {r.human_review_required && <span className="badge review">Human review required</span>}
                {r.provenance.coach_hint && <p className="hint">Hint: {r.provenance.coach_hint}</p>}
                <div className="row gap">
                  <button className="btn small" onClick={() => feedback(r.id, 'helpful')}>Helpful</button>
                  <button className="btn small" onClick={() => feedback(r.id, 'accept')}>Accept</button>
                  <button className="btn small warn" onClick={() => feedback(r.id, 'contest')}>Contest</button>
                  {canOverride && <button className="btn small" onClick={() => setOverrideFor(r.id)}>Request override</button>}
                </div>
                {overrideFor === r.id && (
                  <div className="override-form">
                    <label>New kind
                      <select value={overrideKind} onChange={(e) => setOverrideKind(e.target.value)}>
                        {['practice', 'explanation', 'review', 'diagnostic'].map((k) => <option key={k}>{k}</option>)}
                      </select>
                    </label>
                    <label>Reason <input value={reason} onChange={(e) => setReason(e.target.value)} /></label>
                    <button className="btn primary small" onClick={() => proposeOverride(r.id)}>Propose (needs a second approver)</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {lastApproval && <p className="banner info" data-testid="approval-created">Approval {lastApproval.id.slice(0, 8)} created as <strong>{lastApproval.status}</strong>. Open Approvals to continue.</p>}
        </div>
      )}

      <div className="card">
        <h2>Recent runs</h2>
        <table className="table">
          <thead><tr><th>Run</th><th>Status</th><th>Next node</th><th>Created</th></tr></thead>
          <tbody>
            {(runs.data?.items ?? []).map((r) => (
              <tr key={r.id}><td><code>{r.id.slice(0, 8)}</code></td><td><StateBadge state={r.status} /></td>
                <td>{r.next_node ?? '-'}</td><td>{new Date(r.created_at).toLocaleString()}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
