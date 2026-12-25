import { useState, type FormEvent } from 'react';
import { apiCall } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { ErrorBanner } from '../components/ErrorBanner';

interface Doc { id: string; title: string; source_uri: string; document_type: string; chunk_count: number; suspicious_chunks: number; ingested_at: string }
interface Hit { title: string; chunk_index: number; text: string; score: number; suspicious: boolean }

export function Ingestion() {
  const { session } = useAuth();
  const docs = useApi<{ items: Doc[]; total: number }>(session?.role === 'learner' ? null : '/v1/ingestion/documents?limit=20');
  const [title, setTitle] = useState('Descriptive statistics notes');
  const [uri, setUri] = useState('fixture://notes/descriptive.md');
  const [text, setText] = useState('The median is the middle value after sorting. It is resistant to outliers. The mean is sensitive to extreme values and is the arithmetic average.');
  const [query, setQuery] = useState('which measure resists outliers');
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [note, setNote] = useState('');
  const [error, setError] = useState<unknown>(null);

  async function ingest(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    try {
      await apiCall('/v1/ingestion/documents', { method: 'POST', token: session.token,
        body: { title, source_uri: uri, document_type: 'guide', text } });
      docs.reload();
    } catch (err) {
      setError(err);
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    try {
      const out = await apiCall<{ items: Hit[]; note: string }>(`/v1/content/search?q=${encodeURIComponent(query)}&k=3`, { token: session.token });
      setHits(out.items);
      setNote(out.note);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <section className="page">
      <header className="page-head">
        <h1>Ingestion &amp; Search</h1>
        <p className="muted">Load, normalise, dedupe, chunk, scan for prompt injection, embed, and store in pgvector. Retrieved text is untrusted data.</p>
      </header>
      <ErrorBanner error={error ?? docs.error} />
      <div className="pipeline" aria-label="Ingestion pipeline">
        {['Load', 'Normalise', 'Dedupe (sha256)', 'Chunk', 'Scan', 'Embed', 'pgvector'].map((s, i) => (
          <span key={s} className="pipe-step" style={{ animationDelay: `${i * 0.12}s` }}>{s}</span>
        ))}
      </div>
      <div className="grid-2">
        <form className="card form" onSubmit={ingest}>
          <h2>Ingest a document</h2>
          <label>Title <input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
          <label>Source URI <input value={uri} onChange={(e) => setUri(e.target.value)} /></label>
          <label>Text <textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} /></label>
          <button className="btn primary" type="submit" disabled={!session || session.role === 'learner'}>Ingest</button>
        </form>
        <form className="card form" onSubmit={search}>
          <h2>Search tenant content</h2>
          <label>Query <input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
          <button className="btn" type="submit">Search</button>
          {note && <p className="muted small">{note}</p>}
          <ul className="hits" data-testid="search-hits">
            {(hits ?? []).map((h, i) => (
              <li key={i} className="hit">
                <div className="card-head"><strong>{h.title}</strong><span className="muted">score {h.score.toFixed(3)}</span></div>
                <pre className="untrusted">{h.text}</pre>
                {h.suspicious && <span className="badge review">Flagged: possible prompt injection</span>}
              </li>
            ))}
          </ul>
        </form>
      </div>
      <div className="card">
        <h2>Documents</h2>
        <table className="table">
          <thead><tr><th>Title</th><th>Type</th><th>Chunks</th><th>Flagged chunks</th><th>Ingested</th></tr></thead>
          <tbody>
            {(docs.data?.items ?? []).map((d) => (
              <tr key={d.id}><td>{d.title}</td><td>{d.document_type}</td><td>{d.chunk_count}</td>
                <td>{d.suspicious_chunks}</td><td>{new Date(d.ingested_at).toLocaleString()}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
