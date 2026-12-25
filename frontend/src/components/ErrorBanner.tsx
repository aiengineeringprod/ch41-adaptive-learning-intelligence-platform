import { ApiProblem } from '../lib/api';

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const p = error instanceof ApiProblem ? error.problem : { status: 0, code: 'client_error', detail: String(error) };
  return (
    <div className="banner error" role="alert" data-testid="error-banner">
      <strong>{p.status ? `${p.status} ` : ''}{p.code}</strong> {p.detail}
      {p.correlation_id && <span className="cid"> correlation {p.correlation_id}</span>}
    </div>
  );
}
