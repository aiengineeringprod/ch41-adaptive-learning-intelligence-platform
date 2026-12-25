import { useState } from 'react';
import { apiCall } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { StateBadge } from '../components/StateBadge';
import { ApprovalFlowInfographic } from '../components/Infographic';
import { ErrorBanner } from '../components/ErrorBanner';

interface Approval {
  id: string; action: string; status: string; requester_id: string; approver_id: string | null;
  payload: Record<string, string>; payload_hash: string; outcome_detail: string | null; expires_at: string;
}

export function Approvals() {
  const { session } = useAuth();
  const list = useApi<{ items: Approval[]; total: number }>('/v1/approvals?limit=50');
  const [error, setError] = useState<unknown>(null);

  async function act(id: string, verb: 'approve' | 'execute' | 'reconcile') {
    if (!session) return;
    try {
      await apiCall(`/v1/approvals/${id}/${verb}`, { method: 'POST', token: session.token });
      list.reload();
    } catch (e) {
      setError(e);
    }
  }

  return (
    <section className="page">
      <header className="page-head">
        <h1>Approvals</h1>
        <p className="muted">Consequential changes are proposed, approved by a different person, executed once, and reconciled if the outcome is unknown.</p>
      </header>
      <ErrorBanner error={error ?? list.error} />
      <div className="card"><ApprovalFlowInfographic /></div>
      <div className="card">
        <table className="table" data-testid="approvals-table">
          <thead><tr><th>Approval</th><th>Action</th><th>State</th><th>Requester</th><th>Approver</th><th>Binding</th><th>Actions</th></tr></thead>
          <tbody>
            {(list.data?.items ?? []).map((a) => (
              <tr key={a.id}>
                <td><code>{a.id.slice(0, 8)}</code></td>
                <td>{a.action} <span className="muted">to {a.payload.to_kind}</span></td>
                <td><StateBadge state={a.status} /></td>
                <td>{a.requester_id}</td>
                <td>{a.approver_id ?? '-'}</td>
                <td><code title={a.payload_hash}>{a.payload_hash.slice(0, 10)}...</code></td>
                <td className="row gap">
                  {a.status === 'proposed' && a.requester_id !== session?.subject && <button className="btn small" onClick={() => act(a.id, 'approve')}>Approve</button>}
                  {a.status === 'approved' && <button className="btn small primary" onClick={() => act(a.id, 'execute')}>Execute once</button>}
                  {a.status === 'unknown_outcome' && <button className="btn small warn" onClick={() => act(a.id, 'reconcile')}>Reconcile</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {(list.data?.items ?? []).some((a) => a.outcome_detail) && (
          <ul className="muted">
            {(list.data?.items ?? []).filter((a) => a.outcome_detail).slice(0, 5).map((a) => <li key={a.id}>{a.id.slice(0, 8)}: {a.outcome_detail}</li>)}
          </ul>
        )}
      </div>
    </section>
  );
}
