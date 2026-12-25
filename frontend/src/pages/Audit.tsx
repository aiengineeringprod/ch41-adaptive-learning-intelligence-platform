import { useState } from 'react';
import { useApi } from '../lib/useApi';
import { StateBadge } from '../components/StateBadge';
import { ErrorBanner } from '../components/ErrorBanner';

interface Event { id: string; actor_id: string; actor_role: string; action: string; resource_type: string; decision: string; outcome: string; correlation_id: string; approval_id: string | null; created_at: string; details: Record<string, unknown> }

export function Audit() {
  const [page, setPage] = useState(0);
  const limit = 12;
  const audit = useApi<{ items: Event[]; total: number }>(`/v1/audit-events?limit=${limit}&offset=${page * limit}`, [page]);
  const total = audit.data?.total ?? 0;
  return (
    <section className="page">
      <header className="page-head">
        <h1>Audit</h1>
        <p className="muted">Append-only events: actor, action, resource, policy decision, approval and outcome. Secrets and sensitive fields are redacted.</p>
      </header>
      <ErrorBanner error={audit.error} />
      <div className="card">
        <table className="table" data-testid="audit-table">
          <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Resource</th><th>Decision</th><th>Outcome</th><th>Correlation</th></tr></thead>
          <tbody>
            {(audit.data?.items ?? []).map((e) => (
              <tr key={e.id}>
                <td>{new Date(e.created_at).toLocaleTimeString()}</td>
                <td>{e.actor_role}</td>
                <td><code>{e.action}</code></td>
                <td>{e.resource_type}</td>
                <td><StateBadge state={e.decision === 'deny' ? 'failed' : e.decision === 'allow' ? 'succeeded' : 'proposed'} /></td>
                <td>{e.outcome}</td>
                <td><code title={e.correlation_id}>{e.correlation_id.slice(0, 8)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row gap">
          <button className="btn small" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="muted">Page {page + 1} of {Math.max(1, Math.ceil(total / limit))}</span>
          <button className="btn small" disabled={(page + 1) * limit >= total} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </div>
    </section>
  );
}
