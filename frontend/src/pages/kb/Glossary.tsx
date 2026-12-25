import { useMemo, useState } from 'react';
import { GLOSSARY } from '../../content/glossary';

export function Glossary() {
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('All');
  const categories = ['All', ...Array.from(new Set(GLOSSARY.map((t) => t.category)))];
  const rows = useMemo(() => GLOSSARY.filter((t) =>
    (cat === 'All' || t.category === cat) &&
    (t.term + ' ' + t.definition).toLowerCase().includes(q.toLowerCase())), [q, cat]);
  return (
    <section className="page kb">
      <header className="page-head"><h1>Term glossary</h1><p className="muted">Domain and agentic terms used in this project, with plain definitions.</p></header>
      <div className="card toolbar">
        <label>Search <input aria-label="Search terms" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. approval, BKT, pgvector" /></label>
        <label>Category <select aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}>{categories.map((c) => <option key={c}>{c}</option>)}</select></label>
        <span className="muted" data-testid="glossary-count">{rows.length} of {GLOSSARY.length} terms</span>
      </div>
      <div className="term-grid">
        {rows.map((t, i) => (
          <article key={t.term} className="term card" style={{ animationDelay: `${Math.min(i, 12) * 40}ms` }}>
            <span className="tag">{t.category}</span>
            <h3>{t.term}</h3>
            <p>{t.definition}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
