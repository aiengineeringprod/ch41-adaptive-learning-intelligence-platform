import { useEffect, useMemo, useState } from 'react';
import { ErrorBanner } from '../../components/ErrorBanner';

type Op = { method: string; path: string; summary?: string; tags?: string[]; responses: Record<string, { description?: string }>; parameters?: Array<{ name: string; in: string; required?: boolean }>; requestBody?: { content?: Record<string, { schema?: { $ref?: string } }> }; security?: unknown[] };
interface Spec { info: { title: string; version: string; description?: string }; paths: Record<string, Record<string, Op>> }

const METHODS = ['get', 'post', 'put', 'patch', 'delete'];

export function ApiReference() {
  const [spec, setSpec] = useState<Spec | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [filter, setFilter] = useState('');
  useEffect(() => {
    fetch('/openapi.json').then((r) => {
      if (!r.ok) throw new Error(`openapi.json ${r.status}`);
      return r.json() as Promise<Spec>;
    }).then(setSpec).catch((e) => setError(e));
  }, []);
  const ops = useMemo(() => {
    if (!spec) return [] as Array<Op & { key: string }>;
    const out: Array<Op & { key: string }> = [];
    for (const [path, item] of Object.entries(spec.paths)) {
      for (const m of METHODS) {
        const op = (item as Record<string, Op>)[m];
        if (op) out.push({ ...op, method: m.toUpperCase(), path, key: `${m} ${path}` });
      }
    }
    return out.filter((o) => (o.key + (o.summary ?? '')).toLowerCase().includes(filter.toLowerCase()));
  }, [spec, filter]);
  return (
    <section className="page kb">
      <header className="page-head">
        <h1>API Reference</h1>
        <p className="muted">Rendered live from <code>/openapi.json</code>. Interactive try-it-out lives in <a href="/docs" target="_blank" rel="noreferrer">Swagger UI</a>.</p>
      </header>
      <ErrorBanner error={error} />
      {spec && <div className="card toolbar"><span className="muted">{spec.info.title} v{spec.info.version} - {ops.length} operations</span>
        <input aria-label="Filter endpoints" placeholder="Filter by path or summary" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>}
      <div className="endpoint-list">
        {ops.map((o) => {
          const codes = Object.keys(o.responses).sort();
          const body = o.requestBody?.content?.['application/json']?.schema?.$ref?.split('/').pop();
          const needsAuth = !['/v1/health', '/v1/auth/dev-token', '/v1/demo/personas'].includes(o.path);
          const curl = `curl -s -X ${o.method} "http://localhost:8041${o.path.replace(/\{[^}]+\}/g, '<id>')}"${needsAuth ? ' -H "Authorization: Bearer $TOKEN"' : ''}${body ? ' -H "Content-Type: application/json" -d \'{...}\'' : ''}`;
          return (
            <details key={o.key} className="endpoint card" data-testid="endpoint">
              <summary><span className={`method m-${o.method.toLowerCase()}`}>{o.method}</span> <code>{o.path}</code> <span className="muted">{o.summary}</span></summary>
              <dl className="meta">
                <dt>Auth</dt><dd>{needsAuth ? 'Bearer token (OIDC/JWT)' : 'None'}</dd>
                <dt>Tags</dt><dd>{(o.tags ?? []).join(', ')}</dd>
                <dt>Request schema</dt><dd>{body ?? 'none'}</dd>
                <dt>Responses</dt><dd>{codes.map((c) => <span key={c} className="code-chip">{c}</span>)}</dd>
                {(o.parameters ?? []).length > 0 && <><dt>Parameters</dt><dd>{(o.parameters ?? []).map((p) => `${p.name} (${p.in}${p.required ? ', required' : ''})`).join('; ')}</dd></>}
              </dl>
              <pre className="code small">{curl}</pre>
            </details>
          );
        })}
      </div>
    </section>
  );
}
